# Инженерный план построения полностью автоматизированного датасета дерматоскопических изображений с волосами без собственной ручной разметки

## Executive summary

**FACT.** Базовая архитектура из трёх частей — **A: real hair**, **B: paired synthetic**, **C: external real-world test** — методологически правильна, но при жёстком ограничении **NO MANUAL ANNOTATION** её стоит усилить четвёртым слоем: **R: public reference masks**. Причина принципиальная: для реальных дерматоскопических изображений с волосами обычно отсутствует синхронно снятый hair-free target, поэтому PSNR/SSIM нельзя считать на real-world изображениях как full-reference restoration metrics. Кроме того, автоматически созданная hair mask не может служить независимым ground truth для оценки той же автоматической системы. Публичный набор Hossain et al. содержит 500 уже вручную аннотированных бинарных hair masks для изображений из ISIC 2018 и в текущей версии Mendeley распространяется под CC BY 4.0; авторы также сохранили исходные ISIC filenames и приложили материалы по получению первичных masks. citeturn17view1turn16search1

**RECOMMENDATION.** Dataset v1 строить как четыре логических слоя:

| Слой | Источник | Назначение | Статус разметки |
|---|---|---|---|
| **R — reference hair masks** | Hossain Hair Mask Dataset, 500 images | обучение/калибровка автоматического hair-mask pipeline; независимый внутренний Dice/IoU reference | существующая ручная разметка третьей стороны |
| **A — real hair corpus** | SIIM-ISIC 2020 training, 33,126 images | реальные волосы; автоматические pseudo-masks; training/generalization analysis | полностью автоматическая pseudo-label |
| **B — paired synthetic** | high-confidence clean subset из **уже split-нутого** SIIM-ISIC 2020 | корректный paired restoration benchmark | deterministic procedural hair + exact synthetic mask |
| **C — external real test** | DERM12345 | domain generalization на независимом source; никакого обучения | hair presence + masks только автоматические, не ground truth |

SIIM-ISIC 2020 предоставляет 33,126 training JPEG, metadata с patient ID, а metadata v2 — также lesion ID; официальный сайт публикует список 425 duplicate images. Это делает 2020 значительно удобнее для leakage-safe основной выборки, чем простое объединение HAM10000, BCN20000 и разных ISIC Challenges. citeturn18search0 DERM12345 содержит 12,345 дерматоскопических изображений от 1,627 пациентов из Турции, включает patient ID и был выпущен под CC BY; авторский split также выполнялся patient-wise. citeturn17view2

**RATIONALE.** Я не рекомендую объединять HAM10000 + BCN20000 + ISIC 2018 + ISIC 2019 как будто это независимые датасеты. ISIC 2019 официально агрегирует BCN_20000, HAM10000 и MSK; ISIC 2018 Task 3 связан с HAM10000. Текущий ISIC Archive даже показывает 11,720 изображений в коллекции с именем HAM10000, хотя оригинальная публикация HAM10000 описывает 10,015 изображений: имя collection не следует считать идентичным первоначальному release. citeturn18search0turn25view4

**FACT.** В 2025 году отдельная проверка качества HAM10000 показала, что 10,015 изображений соответствуют 7,470 lesion IDs, причём многие lesions имеют несколько изображений; авторы дополнительно нашли визуально пропущенные duplicates. Это хороший пример того, почему одного `lesion_id` недостаточно и почему необходим image-level near-duplicate audit. citeturn21search1

**RECOMMENDATION.** Поскольку собственная ручная разметка запрещена, `has_hair` должен быть **nullable**, а не принудительно бинарным:

```text
True   = high-confidence automated hair-positive
False  = high-confidence automated clean
NULL   = ambiguous / detectors disagree
```

Не следует превращать `NULL` в `False`: это будет систематически загрязнять clean subset, особенно светлыми, тонкими и размытыми волосами.

**RECOMMENDATION.** Основной synthetic generator — **procedural**, а не копирование hair patches из чужих изображений. Это уменьшает лицензионное наследование, риск переноса фрагментов кожи и зависимости от ограниченных доноров. Реальные распределения толщины, длины, кривизны, mask area и цвета следует измерять на 500 существующих public masks, а не задавать числа «на глаз». SHD действительно использует перенос реальных волос, но его текущие условия разрешают только personal non-commercial research, запрещают redistribution и прямо запрещают derivative works; следовательно, SHD нельзя использовать как источник волос для создаваемого передаваемого датасета. citeturn26view0

### Целевой масштаб

Числа ниже — **RECOMMENDATION / target**, а не утверждение о фактической prevalence волос. Hair prevalence в SIIM-ISIC 2020 публично не подтверждена, поэтому после автоматического screening tier должен пройти coverage gate.

| Tier | Real high-confidence hair A | Existing public masks R | Clean source images B | Synthetic pairs B | External real C |
|---|---:|---:|---:|---:|---:|
| Minimum defensible | 1,200 | 500 | 2,000 | 4,800 | 300 |
| **Recommended** | **4,000** | **500** | **6,000** | **14,400** | **800** |
| Extended | ≥8,000 target | 500 | 10,000 | 31,000 | 1,500 + stress sources |

Для recommended synthetic set:

```text
clean_train = 4,200 × 3 variants = 12,600 pairs
clean_val   =   900 × 1 variant  =    900 pairs
clean_test  =   900 × 1 variant  =    900 pairs
                                      14,400 total
```

Три training variants дают разнообразие без чрезмерного пере-взвешивания одного lesion; validation/test получают ровно один frozen variant, чтобы метрики не были искусственно коррелированы повторными версиями одного target.

**Критическая оговорка.** Если автоматический hair pipeline не способен получить требуемые 4,000 `pseudo_high` images с заранее определённым precision gate на public reference masks, нельзя ослаблять threshold ради достижения quota. Тогда recommended tier считается **FAILED**, а не искусственно «дособирается».

## Recommended dataset architecture and methodological constraints

### Ground-truth problem

Для пары

```text
real dermoscopy with hair -> same acquisition without hair
```

истинного target обычно нет. Следовательно:

```text
Real hairy image:
    Dice/IoU    -> только при наличии независимой hair mask
    PSNR/SSIM   -> INVALID как restoration metric без реального clean target

Synthetic pair:
    clean image
        ↓ deterministic corruption
    synthetic hairy image + exact mask

    PSNR / SSIM / LPIPS / masked metrics -> VALID
```

Публичный hair-mask dataset Hossain et al. даёт как раз отдельный источник существующих real-hair masks, но эти 500 изображений происходят из ISIC 2018, поэтому они не являются независимым внешним доменом относительно ISIC-derived данных. citeturn17view1

### Итоговая логическая схема

```mermaid
flowchart TD
    S[Verified source registry] --> D[Download immutable raw data]
    D --> I[Integrity + metadata normalization]
    I --> E[Exact duplicate graph]
    E --> N[Near-duplicate + cross-source graph]
    N --> G[Patient / lesion / visual grouping]

    R[Hossain 500 public real hair masks] --> CAL[Hair pipeline training/calibration]
    CAL --> H[Automatic hair screening + pseudo masks]

    G --> H
    H --> A[Dataset A: real hair]
    H --> C0[High-confidence clean candidates]

    G --> SPLIT[Group-aware split BEFORE synthesis]
    C0 --> SPLIT

    SPLIT --> ST[clean_train]
    SPLIT --> SV[clean_val]
    SPLIT --> SX[clean_test]

    R --> DIST[Measure empirical hair distributions]
    DIST --> GEN[Deterministic procedural generator]

    ST --> GEN
    SV --> GEN
    SX --> GEN
    GEN --> B[Dataset B: paired synthetic]

    EXT[DERM12345, never used upstream] --> EXD[Cross-source dedup]
    EXD --> EXH[Automatic hair screening]
    EXH --> C[Dataset C: external real test]

    A --> QA[Automated dataset QA]
    B --> QA
    C --> QA
    QA --> FREEZE[Dataset v1.0.0 freeze]
```

### Inclusion / exclusion

**INCLUDE — RECOMMENDATION**

| Criterion | Rule |
|---|---|
| Modality | confirmed source dermoscopy or metadata `image_type=dermoscopy`; otherwise automated modality confidence must exceed frozen threshold |
| Decode | Pillow verification **and** independent OpenCV decode succeed |
| Dimensions | hard minimum `min(width,height) >= 256`; 256–511 flagged `low_resolution=true` |
| Channels | decoded RGB/gray accepted; processed representation always canonical RGB |
| FOV | usable dermoscopic field remains; small black borders may remain but are flagged |
| Provenance | source ID or deterministic fallback hash exists |
| License | source license captured; build policy permits current use |
| Duplicates | image is canonical member or retained provenance alias but not duplicate training sample |
| Leakage | belongs to a resolved split group |
| Hair role | real A: high-confidence positive; synthetic clean: high-confidence negative |

**EXCLUDE / QUARANTINE — RECOMMENDATION**

```text
corrupt / zero-byte / truncated
non-dermoscopic clinical photograph
screenshot / collage / device UI
min dimension < 256
constant / almost-empty image
unknown provenance
license incompatible with build policy
exact duplicate non-canonical copy
ambiguous near-duplicate that cannot safely be grouped
severe text/ruler/artifact coverage that destroys useful FOV
```

Не следует исключать hair-positive image только из-за ruler, bubble или border: эти случаи важны для false-positive analysis. Они должны удаляться лишь когда изображение практически непригодно.

### Compact automatic hair taxonomy

Литература по hair removal часто рассматривает цвет, толщину, плотность и geometry, но для полностью автоматического датасета субъективные categories лучше заменить вычисляемыми величинами. DullRazor исторически использовал morphology-based detection тёмных волос; Frangi-like filters дают line/vessel response и полезны как detector component, но сами по себе не различают hair и vessels. citeturn9search0turn24view10

**RECOMMENDATION:**

| Field | Автоматическое определение |
|---|---|
| `has_hair` | nullable bool из calibrated ensemble |
| `hair_score` | `[0,1]`, confidence score, не называть probability без calibration |
| `hair_density` | `S0..S4`, S1–S4 по quartiles `mask_fraction_fov` public-reference masks |
| `hair_thickness` | `thin/medium/thick/mixed`, через local width `2×distance_transform` вдоль skeleton; границы q33/q67 reference distribution |
| `hair_color` | `dark/light/mixed/unknown`, через CIELAB contrast к локальному skin ring |
| `hair_crosses_lesion` | bool только если имеется reliable lesion mask; иначе NULL |
| `hair_mask_fraction` | hair pixels / valid FOV pixels |
| `hair_component_count` | connected components после topology cleanup |
| `hair_skeleton_length_norm` | total skeleton length / image diagonal |
| `hair_orientation_entropy` | circular orientation distribution |
| `hair_curvature` | tangent-angle change along skeleton |

Пороговые q25/q50/q75, q33/q67 **не записываются вручную в код**: `13_fit_synthetic_distributions.py` вычисляет их из frozen reference masks.

### Other-artifact taxonomy

Не нужно дорого создавать artifact masks. Достаточно автоматических lightweight flags:

```text
has_ruler
has_marker
has_bubbles
has_border
has_reflection
has_gel
has_vessel_like_lines
artifact_confidence_*
```

MILK10k особенно полезен как **extended QA source**: его metadata содержит автоматически полученные MONET probabilities для групп `hair`, `vasculature`, `gel/fluid` и `skin markings/pen ink`, но это model-derived concept probabilities, а не ручные pixel hair masks. Dataset содержит 10,480 изображений, организованных в 5,240 пар clinical + dermoscopy; лицензия на официальной странице ISIC — CC BY-NC. citeturn21search2turn22search1

## Verified source, hair-specific and licensing audit

Ниже исходная требуемая audit schema разбита на несколько таблиц по `dataset_name`, иначе 35+ столбцов становятся практически нечитаемыми. `UNKNOWN` означает, что я не нашёл первичного подтверждения; `NOT VERIFIED` — что существование/доступность заявлялась, но текущее содержимое или право не удалось подтвердить достаточно надёжно.

### Source identity, paper, access and base licensing

| dataset_name | official_name | official_url | original_paper | DOI | repository | download_method | currently_accessible | registration_required | license | terms_of_use_url | redistribution_allowed | derivative_annotations_allowed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ISIC Archive | International Skin Imaging Collaboration Archive | https://www.isic-archive.com/ | ISIC publications vary by collection | varies | official Archive / CLI | CLI/API/AWS snapshot | YES | public data: generally NO | **per-image CC0 / CC BY / CC BY-NC** | https://www.isic-archive.com/blank-1 | depends per image | depends per image |
| ISIC 2016 | ISIC 2016 Challenge | https://challenge.isic-archive.com/data/ | Gutman et al. | arXiv:1605.01397 | official challenge | direct bundle | YES | NO on direct challenge page | CC0 | challenge page | YES | YES |
| ISIC 2017 | ISIC 2017 Challenge | same | Codella et al. | arXiv:1710.05006 | official challenge | direct bundle | YES | NO | CC0 | challenge page | YES | YES |
| ISIC 2018 | ISIC 2018 Challenge | same | Codella et al. | arXiv:1902.03368 | official challenge | direct bundle | YES | NO | Task1/2 CC0; Task3 CC BY-NC | challenge page | per release | per release |
| ISIC 2019 | ISIC 2019 Challenge | same | Tschandl/HAM + BCN/MSK citations | dataset aggregate | official challenge | direct bundle | YES | NO | CC BY-NC | challenge page | YES, NC conditions | YES, NC conditions |
| SIIM-ISIC 2020 | SIIM-ISIC 2020 Challenge Dataset | same | Rotemberg et al. | 10.1038/s41597-021-00815-z; dataset 10.34970/2020-ds01 | official challenge | JPEG/DICOM bundles | YES | NO on challenge downloads | CC BY-NC 4.0 | challenge page | YES, NC conditions | YES, NC conditions |
| HAM10000 | HAM10000 original release | Harvard Dataverse / ISIC | Tschandl et al. | 10.1038/sdata.2018.161; Dataverse 10.7910/DVN/DBW86T | Harvard Dataverse / ISIC | bundle | YES | NOT VERIFIED | CC BY-NC in ISIC collection | ISIC collection metadata | YES, NC | YES, NC |
| BCN20000 | BCN20000: Dermoscopic Lesions in the Wild | https://api.isic-archive.com/collections/249/ | Hernández-Pérez et al. | 10.1038/s41597-024-03387-w | ISIC / paper repository | collection download | YES | NO for public ISIC collection | standalone exact license UNKNOWN; ISIC 2019 aggregate CC BY-NC | collection / challenge terms | build-mode dependent | build-mode dependent |
| Derm7pt | Seven-Point Checklist Dermatology Dataset | http://derm.cs.sfu.ca | Kawahara et al. | 10.1109/JBHI.2018.2824327 | author GitHub only has preprocessing | external project download | landing/reference YES; payload NOT VERIFIED | UNKNOWN | **UNKNOWN** | UNKNOWN | UNKNOWN | UNKNOWN |
| PH2 | PH² Database | https://www.fc.up.pt/addi/ph2%20database.html | Mendonça et al. | DOI NOT VERIFIED here | official university page | registration + download | YES | YES | research/education only | same official page | **NO** | UNKNOWN |
| PAD-UFES-20 | PAD-UFES-20 | Mendeley / ISIC | Pacheco et al. | 10.1016/j.dib.2020.106221 | Mendeley + ISIC | bundle | YES | NOT VERIFIED | exact data license NOT VERIFIED in this audit | source repository | UNKNOWN | UNKNOWN |
| DERM12345 | DERM12345 | Harvard Dataverse / ISIC | Yilmaz et al. | 10.1038/s41597-024-04104-3; data 10.7910/DVN/DAXZ7P | Harvard Dataverse | bundle | YES | NO/NOT REQUIRED for public data | **CC BY** | Dataverse record | YES* | YES* |
| HIBA | Hospital Italiano de Buenos Aires Skin Lesions | https://api.isic-archive.com/collections/251/ | HIBA data descriptor | 10.34970/587329 dataset DOI | ISIC + authors GitHub | ISIC collection | YES | NO | **UNKNOWN in verified material** | ISIC attribution page | UNKNOWN | UNKNOWN |
| MILK10k | MILK10k | https://api.isic-archive.com/doi/milk10k/ | Tschandl et al. | 10.1016/j.jid.2025.06.1594; dataset 10.34970/648456 | ISIC | complete bundle | YES | NO | CC BY-NC | official DOI page | YES, NC | YES, NC |
| Hossain Hair Masks | A skin lesion hair mask dataset with fine-grained annotations v2 | https://data.mendeley.com/datasets/j5ywpd2p27/2 | Hossain et al. | 10.1016/j.dib.2023.109249; data 10.17632/j5ywpd2p27.2 | Mendeley Data | Download All | YES | NO apparent for public files | **CC BY 4.0** | Mendeley record | YES* | YES* |
| SHD | Skin Hair Dataset | https://skin-hairdataset.github.io/SHD/ | project benchmark | UNKNOWN | Google Drive linked by official page | linked folder | link advertised | individual user conditions | custom research agreement | official site | **NO** | **NO** |
| Jütte synthetic benchmark | Advancing dermoscopy through a synthetic hair benchmark… | publisher | Jütte et al. | 10.1117/1.JBO.29.11.116003 | public package NOT VERIFIED | reasonable request per paper | NOT open-download verified | request | UNKNOWN for requested dataset | publisher | UNKNOWN | UNKNOWN |
| DullRazor | DullRazor algorithm | paper only | Lee et al. | 10.1016/S0010-4825(97)00020-6 | public canonical dataset NOT VERIFIED | — | **NO verified dataset** | — | — | — | — | — |

ISIC explicitly states that permissions are attached to **individual images**: CC0 permits unrestricted purpose, CC BY permits commercial use with attribution, while CC BY-NC is limited to non-commercial use with attribution. ISIC warns that rights not granted by the assigned license require permission from the rights holder. citeturn25view3 Challenge bundles separately declare their aggregate licenses; 2016/2017 are CC0, ISIC 2018 Task 3, 2019 and 2020 are CC BY-NC. citeturn18search0

PH2's official page explicitly restricts the database to research/educational use and states that redistribution and commercial use are not allowed. citeturn23search0 SHD is stricter: personal non-commercial research only, no redistribution/publishing, no sharing the download link, and no derivative works. citeturn26view0

### Size, grouping and metadata audit

| dataset_name | commercial_use | number_of_images | number_of_patients | number_of_lesions | patient_id_available | lesion_id_available | image_id_available | image_resolution | image_format | dermoscopy_only | clinical_images_present | diagnosis_labels | metadata_available | device_metadata |
|---|---|---:|---:|---:|---|---|---|---|---|---|---|---|---|---|
| ISIC Archive | per image | dynamic | varies | varies | collection-dependent | collection-dependent | YES | heterogeneous | heterogeneous | NO | YES | varies | YES | varies |
| ISIC 2016 | YES | 900 train + 379 test | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | YES | heterogeneous | JPEG | YES | NO | YES | challenge data | UNKNOWN |
| ISIC 2017 | YES | 2,000 train; validation/test also published | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | YES | heterogeneous | JPEG | YES | NO | YES | challenge data | UNKNOWN |
| ISIC 2018 Task1/2 | YES | 2,594 train; 100 val; 1,000 test | UNKNOWN | grouping availability source-dependent | NO verified patient field | lesion context available in challenge data | YES | heterogeneous | JPEG | YES | NO | lesion task labels | YES | UNKNOWN |
| ISIC 2018 Task3 | NO commercial | 10,015 train; 193 val; 1,512 test | UNKNOWN | 7,470 for original HAM training component reported separately | NO standard patient ID verified | lesion grouping supplemental file | YES | mostly 600×450 for HAM component, heterogeneous aggregate | JPEG | YES | NO | YES | YES | limited |
| ISIC 2019 | NO commercial | 25,331 train + 8,238 test | UNKNOWN | UNKNOWN | NO verified | common lesion identifier in training metadata | YES | heterogeneous | JPEG | YES | NO | YES | age/sex/site/lesion identifier | limited |
| SIIM-ISIC 2020 | NO commercial | 33,126 train + 10,982 test | 2,056 reported for dataset descriptor | UNKNOWN exact lesions | **YES** | **YES in train metadata v2** | YES | heterogeneous | JPEG/DICOM | YES | NO | train labels | rich | site + source context, exact device incomplete |
| HAM10000 original | NO commercial | **10,015** | UNKNOWN | **7,470 lesion IDs** | NO verified patient field | YES | YES | 600×450 | JPEG | YES | NO | seven diagnostic groups | YES | some acquisition metadata limited |
| BCN20000 | build-dependent | **18,946** | UNKNOWN | ISIC current: 5,440 specified; publication reports different accounting | no current ISIC patients | YES in collection for many images | YES | heterogeneous | image files via ISIC | YES | NO | YES | YES | UNKNOWN/partial |
| Derm7pt | UNKNOWN | ~2,000 clinical+dermoscopy images reported | UNKNOWN | UNKNOWN | UNKNOWN | case metadata exists, exact semantics VERIFY | YES | heterogeneous | UNKNOWN | **NO** | **YES** | diagnosis + seven-point checklist | YES | UNKNOWN |
| PH2 | NO | **200** | UNKNOWN | 200 melanocytic lesions | NO verified | image/lesion mapping implicit; separate lesion ID NOT VERIFIED | YES | 768×560 reported by publication | RGB images | YES | NO | 80 common nevus / 80 atypical / 40 melanoma | YES | same acquisition system described |
| PAD-UFES-20 | UNKNOWN | 2,298 | 1,373 | current ISIC: 1,891 specified | YES | YES | YES | heterogeneous smartphone | PNG | **NO** | **YES, clinical only** | YES | rich | smartphone-related |
| DERM12345 | YES under CC BY | **12,345** | **1,627** | exact unique lesion count NOT VERIFIED | **YES** | unique lesion handling exists but explicit lesion_id field NOT VERIFIED | **YES** | high-resolution, heterogeneous | JPEG | **YES** | no clinical photos in released dermoscopy dataset | 40 subclasses | YES | several dermatoscope/device families described |
| HIBA | UNKNOWN | **1,616** frozen collection | **623** | **1,246** | YES in collection grouping | YES | YES | heterogeneous | UNKNOWN | NO | YES | YES | YES | UNKNOWN |
| MILK10k | NO commercial | 10,480 = 5,240 modality pairs | UNKNOWN | **5,240** | patient metadata exists; explicit ID field NOT VERIFIED here | paired lesion relation YES | YES | heterogeneous | images | NO | **YES: paired clinical + dermoscopy** | 11 broad diagnostic groups | YES | source/institution context |
| Hossain 500 | YES under CC BY | **500** | UNKNOWN | UNKNOWN | UNKNOWN | mapping via original ISIC IDs possible | **YES: original names retained** | source-dependent | image + binary mask | YES | NO | source metadata recoverable | mask package + originals | UNKNOWN |
| SHD | NO | **252 synthetic; 77 clean base images; 84 unique masks** | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | YES files | UNKNOWN | images/masks | YES | NO | inherited source context | package | UNKNOWN |
| Jütte benchmark | UNKNOWN | 1,064 reported in paper | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | YES | NO | secondary | paper | UNKNOWN |
| DullRazor | — | **no canonical downloadable dataset verified** | — | — | — | — | — | — | — | — | — | — | — | — |

The SIIM-ISIC 2020 challenge page explicitly provides both original metadata and v2 metadata adding lesion IDs, plus a 425-image duplicate list. citeturn18search0 BCN20000’s current ISIC collection contains 18,946 images and reports 5,440 specified lesions; its data descriptor identifies it as a dermoscopic Hospital Clínic Barcelona dataset. citeturn24view1 DERM12345 provides 12,345 dermoscopic JPEG images from 1,627 patients and patient IDs in metadata. citeturn17view2 HIBA's frozen collection reports 1,616 images, 1,246 lesions and 623 patients and explicitly mixes clinical and dermoscopy. citeturn24view4 PAD-UFES-20 is a **clinical smartphone** dataset, not dermoscopy, despite being available in ISIC; therefore it should not enter the main hair-removal build. citeturn24view5

### Hair, artifacts, duplicates and source overlap

| dataset_name | hair_annotations_available | artifact_annotations_available | hair_prevalence_known | hair_free_images_available | known_duplicates | known_overlap_with_other_datasets | recommended_role | comments |
|---|---|---|---|---|---|---|---|---|
| ISIC Archive | collection-dependent; no universal hair mask | varies | NO | no curated global clean label | unknown at archive scale | extensive collection nesting | source registry | never treat archive collection names as independent cohorts |
| ISIC 2016 | NO hair mask | lesion masks/features, not hair artifacts | NO | no clean label | UNKNOWN | legacy ISIC overlap possible | audit only | small, no robust patient grouping |
| ISIC 2017 | NO | lesion annotations, not hair | NO | no | UNKNOWN | legacy overlap possible | audit only | same |
| ISIC 2018 | **500 external Hossain masks correspond to a subset** | lesion masks/features available by task | NO | no explicit clean label | UNKNOWN | Task3 includes HAM/MSK lineage | public-reference parent source | Hossain IDs must be grouped with originals |
| ISIC 2019 | NO | no hair mask | NO | no | UNKNOWN | **contains BCN + HAM + MSK** | do not add independently to 2020 build | major cross-source overlap risk |
| SIIM-ISIC 2020 | NO native hair masks | NO hair-specific | NO | no | **425 listed duplicate images** | contributors overlap historically with ISIC collections; exact image overlap must be computed | **PRIMARY A/B source** | strong patient/lesion metadata |
| HAM10000 | NO | no hair-specific | NO | no | same-lesion multiples + additional missed near-duplicates reported | component of ISIC 2018/2019 | audit; optional ablation | not independent from challenge sets |
| BCN20000 | NO | no hair mask | NO | no | UNKNOWN | component of ISIC 2019 | audit; optional extra source | challenging acquisition sites |
| Derm7pt | NO | seven-point lesion criteria, not hair artifacts | NO | no | UNKNOWN | UNKNOWN | exclude main build | mixed modality + license unclear |
| PH2 | NO hair masks | dermoscopic structures/lesion masks | NO | no label | UNKNOWN | UNKNOWN | optional restricted stress set only | cannot redistribute |
| PAD-UFES-20 | NO | clinical metadata | irrelevant | irrelevant | UNKNOWN | in ISIC | **EXCLUDE** | wrong modality |
| DERM12345 | NO | no hair masks | NO | no | authors removed 280 raw duplicate files during dataset construction | currently mirrored/available through ISIC, same source | **EXTERNAL C** | cross-dedup against training still mandatory |
| HIBA | NO verified | UNKNOWN | NO | no | UNKNOWN | mirrored in ISIC | extended external stress | filter dermoscopy only |
| MILK10k | **hair concept probability, not pixel mask** | MONET concept probabilities for vessels/gel/ink/etc. | concept scores available, prevalence not canonical | no clean GT | same-lesion links to previous ISIC supplied when applicable | explicit previous-ISIC links | extended QA | useful artifact screening source |
| Hossain 500 | **YES, binary real-hair masks** | no general artifact masks | selected hair patterns, not population prevalence | NO | must dedup against ISIC2018 | **subset of ISIC2018** | **REFERENCE R** | best verified public mask source found |
| SHD | synthetic masks | synthetic hair | predefined low/medium/high counts | 77 base non-hair images | generated variants correlated | based on ISIC | literature only | license prohibits derivatives/redistribution |
| Jütte | synthetic masks | synthetic hair | controlled synthetic | selected clean images | correlated synthetic variants possible | ISIC-derived context in study | literature precedent | downloadable package not verified |
| DullRazor | algorithm only | — | — | — | — | — | classical detector component | do not call it a dataset |

The Hossain package explicitly contains `dermoscopic_image`, `hair_mask` and overlay directories; mask pixels use white for hair and black for background. The authors state that 500 source images were handpicked from CC0-licensed ISIC 2018 images and that initial masks were generated by a U-Net workflow before editing; exact inter-annotator reliability statistics are not published on the dataset landing page. citeturn17view1 Therefore I would call these **public reference labels**, not unquestionable clinical gold standard.

SHD has 77 hair-free bases, 84 unique masks and 252 generated examples across three density groups and three hair colours, but its official terms explicitly preclude the derivative/redistribution workflow required here. citeturn26view0

### Hair-specific search conclusion

Queries audited included:

```text
dermoscopy hair segmentation dataset
dermoscopic hair mask dataset
hair removal dermoscopy dataset
DullRazor dataset
skin lesion hair segmentation dataset
dermoscopy artifact segmentation
dermoscopy hair annotation
dermoscopic image hair ground truth
```

**Final result of the search:**

1. **Hossain 500 — USE.** Real dermoscopic images, existing manually prepared binary hair masks, current downloadable Mendeley package, CC BY 4.0. citeturn17view1
2. **SHD — DO NOT USE AS DERIVATIVE SOURCE.** Synthetic paired data exist, but current agreement prohibits derivative works and redistribution. citeturn26view0
3. **Jütte et al. synthetic benchmark — LITERATURE ONLY in v1.** The work is a useful procedural-synthetic precedent, but the current paper's data availability statement does not provide a verified open-download package; data are described as available upon reasonable request. citeturn15search2turn24view8
4. **DullRazor — NOT A VERIFIED DATASET.** It is a 1997 hair-removal algorithm/paper; I did not verify any canonical downloadable “DullRazor dataset.” citeturn9search0
5. Other paper-specific hair datasets/checkpoints encountered without current authoritative downloadable artifact/license are **NOT VERIFIED** and should not enter `sources.lock.yaml`.

### Critical redistribution matrix

`YES*` below means allowed in principle under the stated Creative Commons conditions, **not** a legal guarantee.

| Source | downloadable | registration | DUA/custom agreement | research-only | commercial | derivatives | create masks | publish masks | redistribute source images | transfer prepared dataset |
|---|---|---|---|---|---|---|---|---|---|---|
| ISIC 2016/17 CC0 | YES | NO | NO | NO | YES | YES | YES | YES | YES | YES* |
| ISIC 2018 Task1/2 CC0 | YES | NO | NO | NO | YES | YES | YES | YES | YES | YES* |
| ISIC 2018 Task3 | YES | NO | CC BY-NC | effectively NC | NO | YES, NC | YES, NC | YES, NC | YES, NC | YES*, NC |
| ISIC 2019 | YES | NO | CC BY-NC | NC | NO | YES, NC | YES, NC | YES, NC | YES, NC | YES*, NC |
| SIIM-ISIC 2020 | YES | NO | CC BY-NC | NC | **NO** | YES, NC | YES, NC | YES, NC | YES, NC | YES*, NC |
| HAM10000 via ISIC | YES | NOT VERIFIED | CC BY-NC | NC | NO | YES, NC | YES | YES, NC | YES, NC | YES*, NC |
| BCN standalone | YES | NO in ISIC | exact standalone terms UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **LEGAL REVIEW** |
| PH2 | YES | YES | source terms | **YES** | **NO** | UNKNOWN | UNKNOWN | UNKNOWN | **NO** | **NO images** |
| Derm7pt | advertised | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **LEGAL REVIEW** |
| DERM12345 | YES | public | CC BY | NO | YES* | YES* | YES* | YES* | YES* | YES* |
| HIBA | YES | NO | license NOT VERIFIED | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | **LEGAL REVIEW** |
| MILK10k | YES | NO | CC BY-NC | NC | NO | YES, NC | YES | YES, NC | YES, NC | YES*, NC |
| Hossain 500 | YES | NO apparent | CC BY | NO | YES* | YES* | YES | YES* | YES* subject source image rights | YES* |
| SHD | YES link | individual terms | **YES** | YES | **NO** | **NO** | **NO derivative** | NO without permission | **NO** | **NO** |

For ISIC, per-image metadata remains authoritative even when a collection has aggregate licensing text. citeturn25view3

### Recommended transfer model

Даже для CC-licensed sources я рекомендую **не передавать physical source images по умолчанию**. Доставка:

```text
release-v1/
├── manifests/
├── annotations/
│   └── public_reference_masks/       # только когда лицензия разрешает
├── configs/
├── scripts/
├── source_registry/
├── checksums/
├── models/
│   └── hair_screening/
├── splits/
└── reports/
```

а не:

```text
release-v1/images/all_public_sources.zip
```

Особенно важно: synthetic image, созданный поверх CC-BY-NC source image, сам содержит почти всё исходное изображение и не превращается автоматически в «свободный новый файл». Для внешней передачи safest architecture — manifest + seed + generator + download/build scripts, а юридический статус производных файлов хранить в `license_transfer_status`.

## Automated dataset construction design

### Directory structure

```text
dataset/
├── data/
│   ├── raw/                         # IMMUTABLE
│   │   ├── isic2020/
│   │   ├── hossain500/
│   │   └── derm12345/
│   ├── interim/
│   │   ├── decoded/
│   │   ├── fov_masks/
│   │   ├── embeddings/
│   │   ├── duplicate_candidates/
│   │   ├── pseudo_masks/
│   │   └── clean_candidates/
│   ├── processed/
│   │   └── images/
│   └── synthetic/
│       └── v1/
│           ├── hairy/
│           ├── masks/
│           ├── alpha/
│           └── metadata/
├── annotations/
│   └── public_reference/
│       └── hossain500/
├── manifests/
│   ├── sources.parquet
│   ├── raw.parquet
│   ├── duplicate_edges.parquet
│   ├── duplicate_groups.parquet
│   ├── master_private_v1.parquet
│   └── master_public_v1.parquet
├── splits/
│   ├── train.csv
│   ├── val.csv
│   ├── internal_test.csv
│   ├── external_test.csv
│   └── reference_masks.csv
├── reports/
│   ├── source_snapshots/
│   ├── logs/
│   ├── tables/
│   └── figures/
├── models/
│   └── hair_screening/
├── configs/
│   ├── sources.yaml
│   ├── integrity.yaml
│   ├── duplicates.yaml
│   ├── hair.yaml
│   ├── synthetic.yaml
│   └── splits.yaml
├── scripts/
│   └── data/
├── tests/
├── pyproject.toml
├── uv.lock
└── Makefile
```

`raw/` никогда не модифицируется. EXIF orientation correction, RGB conversion, cropping, resizing и sanitization пишутся только в `processed/`.

### Stable image UID

**RECOMMENDATION.**

```python
uuid5(
    PROJECT_NAMESPACE,
    f"{source_dataset}|{source_collection}|{source_image_id}"
)
```

Если официальный `source_image_id` отсутствует:

```python
uuid5(
    PROJECT_NAMESPACE,
    f"{source_dataset}|sha256:{raw_sha256}"
)
```

Synthetic UID:

```python
uuid5(
    PROJECT_NAMESPACE,
    f"synthetic|{clean_source_uid}|{generator_version}|{seed}"
)
```

Это не зависит от локального filename и сохраняет traceability.

### Master manifest schema

Основной формат — **Parquet / PyArrow**, CSV является read-only export для отчётов.

| Field | Type | Nullable | Allowed / rule | Required | Description |
|---|---|---:|---|---:|---|
| `dataset_version` | string | no | SemVer | yes | версия build |
| `image_uid` | string/UUID | no | unique | yes | stable project UID |
| `source_dataset` | string | no | registry key | yes | dataset origin |
| `source_collection` | string | yes | registry key | yes | frozen collection/release |
| `source_image_id` | string | yes | source value | yes unless hash fallback | original ID |
| `source_patient_id` | string | yes | source value | private manifest | raw public/pseudonymous patient ID |
| `source_lesion_id` | string | yes | source value | optional | original lesion ID |
| `source_url` | string | yes | frozen source URL | yes | provenance |
| `source_license` | string | no | normalized SPDX/CC/custom | yes | image license |
| `source_terms_url` | string | yes | URL | yes when terms exist | license evidence |
| `license_transfer_status` | category | no | `distributable/noncommercial_only/nonredistributable/unknown` | yes | release gate |
| `downloaded_at` | timestamp UTC | no | ISO | yes | acquisition provenance |
| `local_path` | string | no | relative | yes | file path |
| `sha256` | fixed string | no | 64 hex | yes | raw file hash |
| `pixel_sha256` | fixed string | no | 64 hex | yes | canonical decoded-pixel hash |
| `phash` | string/uint64 | no | fixed hash | yes | near-dup signal |
| `dhash` | string/uint64 | no | fixed hash | yes | near-dup signal |
| `whash` | string/uint64 | no | fixed hash | yes | near-dup signal |
| `width` | int32 | no | >0 | yes | decoded width |
| `height` | int32 | no | >0 | yes | decoded height |
| `channels` | int8 | no | `1/3/4` raw | yes | decoded channels |
| `file_format` | category | no | JPEG/PNG/DICOM/... | yes | source format |
| `file_size` | int64 | no | >0 | yes | raw bytes |
| `exif_orientation` | int8 | yes | EXIF values | optional | source orientation |
| `diagnosis` | string | yes | source vocabulary | optional | raw diagnosis |
| `diagnosis_group` | category | yes | normalized config | optional | project normalization |
| `is_dermoscopy` | bool | yes | true/false/null | yes | modality status |
| `modality_confidence` | float32 | yes | `[0,1]` | optional | automatic modality score |
| `has_hair` | bool | yes | true/false/null | yes | tri-state automatic result |
| `hair_score` | float32 | yes | `[0,1]` | yes for screened | ensemble score |
| `hair_density` | category | yes | `S0..S4/unknown` | optional | derived density |
| `hair_thickness` | category | yes | `thin/medium/thick/mixed/unknown` | optional | derived width |
| `hair_color` | category | yes | `dark/light/mixed/unknown` | optional | automatic contrast class |
| `hair_crosses_lesion` | bool | yes | true/false/null | optional | requires lesion mask |
| `hair_mask_fraction` | float32 | yes | `[0,1]` | optional | mask / FOV |
| `has_hair_mask` | bool | no | true/false | yes | mask availability |
| `hair_mask_path` | string | yes | relative | optional | binary mask |
| `hair_mask_source` | category | yes | `public_manual_reference/pseudo_ensemble/synthetic/none` | yes | provenance of mask |
| `hair_mask_confidence` | float32 | yes | `[0,1]` | optional | pseudo confidence |
| `hair_pipeline_version` | string | yes | git/model version | required for pseudo | pipeline version |
| `annotation_status` | category | no | `reference/pseudo_high/pseudo_medium/pseudo_low/none` | yes | truth status |
| `annotator_id` | string | yes | NULL in project-generated data | compatibility | no own annotators |
| `reviewer_id` | string | yes | NULL | compatibility | no manual review |
| `has_ruler` | bool | yes | tri-state | optional | automatic artifact |
| `has_marker` | bool | yes | tri-state | optional | automatic artifact |
| `has_bubbles` | bool | yes | tri-state | optional | automatic artifact |
| `has_border` | bool | yes | tri-state | optional | automatic artifact |
| `has_reflection` | bool | yes | tri-state | optional | automatic artifact |
| `synthetic` | bool | no | true/false | yes | synthetic flag |
| `clean_source_uid` | UUID/string | yes | valid UID | required synthetic | parent target |
| `synthetic_generator_version` | string | yes | version | synthetic | generator provenance |
| `synthetic_seed` | uint64 | yes | deterministic | synthetic | exact replay seed |
| `synthetic_severity` | category | yes | `S0..S4` | synthetic | severity |
| `synthetic_hair_count` | int32 | yes | ≥0 | synthetic | generated strand count |
| `synthetic_mean_width` | float32 | yes | >0 | synthetic | mean rendered width |
| `synthetic_mask_fraction` | float32 | yes | `[0,1]` | synthetic | corruption fraction |
| `duplicate_group_id` | string | yes | group ID | optional | exact duplicates |
| `near_duplicate_group_id` | string | yes | group ID | optional | visual duplicates |
| `patient_group_uid` | string | yes | HMAC/hash | optional | leakage grouping |
| `split_group_uid` | string | no | connected-component ID | yes if included | actual split unit |
| `split` | category | yes | `train/val/internal_test/external_test/reference_only/excluded` | yes | frozen split |
| `exclusion_reason` | category/string | yes | controlled vocabulary | excluded only | filter reason |
| `build_git_commit` | string | no | 40-char commit | yes | reproducibility |
| `notes` | string | yes | free text | optional | exceptional issue |

`annotator_id` и `reviewer_id` остаются NULL: это сознательно сохраняет совместимость schema с возможной будущей v2, но v1 не содержит собственной ручной разметки.

### Reproducible source commands

Официальный `isic-cli` на текущую дату поддерживает загрузку изображений, metadata и фильтрацию metadata по collection ID; официальный пример указывает collection `70` для 2020 Challenge training set. Актуальная PyPI release на момент исследования — 12.5.2 от 25 мая 2026 года, поэтому её следует **pin**, а не ставить `latest`. citeturn25view2

```bash
uv sync --frozen

# Verify what ISIC currently calls collection 70.
isic collection list \
  > reports/source_snapshots/isic_collections.txt

# Download/freeze collection metadata.
isic metadata download --collections 70

# Project-owned acquisition adapters.
python scripts/data/00_audit_sources.py \
  --config configs/sources.yaml

python scripts/data/01_download_sources.py \
  --source isic2020 \
  --resume

python scripts/data/01_download_sources.py \
  --source hossain500 \
  --resume

python scripts/data/01_download_sources.py \
  --source derm12345 \
  --resume
```

`00_audit_sources.py` должен сохранять HTML/JSON snapshot source page, SHA-256 snapshot и дату проверки. Если direct URL upstream изменился, build **падает**, а не молча переходит на Kaggle mirror.

### Scripts

| Script | Purpose | Input | Output | Main libraries / algorithm | Logs + errors + idempotency | Acceptance |
|---|---|---|---|---|---|---|
| `00_audit_sources.py` | freeze URL/license/source state | `sources.yaml` | source registry + snapshots | `requests/httpx`, HTML parser | HTTP status, page SHA; immutable dated snapshots | каждый selected source имеет URL, license state, checked_at |
| `01_download_sources.py` | reproducible download | source registry | `raw/<source>` + receipts | HTTP/official CLI adapters, retry/resume | retry 5xx; `.part`; atomic rename | expected bundles present; hashes recorded |
| `02_build_raw_manifest.py` | inventory | raw dirs | `raw.parquet` | pathlib, PyArrow | unmapped file = error | every file exactly one row |
| `03_validate_images.py` | decode/integrity | raw manifest | validation table | Pillow, OpenCV, pydicom, `jpeginfo` optional | quarantine, never mutate | no included undecodable images |
| `04_normalize_metadata.py` | source schema → master | metadata | normalized Parquet | pandas/Polars/PyArrow | unknown values retained | patient/lesion/source IDs namespaced |
| `05_compute_hashes.py` | content fingerprints | validated files | hashes | hashlib, imagehash | cache by raw SHA | 100% included rows hashed |
| `06_find_exact_duplicates.py` | exact groups | hashes | exact edges/groups | raw SHA + pixel SHA | deterministic union-find | no exact group crosses split later |
| `07_find_near_duplicates.py` | visual candidates | images/hashes | candidate + verified edges | pHash/dHash/wHash → DINOv2 → SIFT/RANSAC | checkpoint embeddings | calibration report exists |
| `08_cross_dataset_duplicates.py` | source overlap | all sources | cross-source edges | source ID map + same cascade | preserve both provenances | all Hossain/ISIC mappings resolved |
| `09_hair_screening.py` | candidate hair scoring | included real images | image-level scores | morphology + line filters + learned scorer | GPU/CPU batches restartable | every eligible image has score/status |
| `10_generate_pseudo_masks.py` | automated hair masks | image scores/models | pseudo-mask PNGs | hair segmenter + classical ensemble + SAM2 refine | model/hash logged | masks binary, dimensions exact, confidence stored |
| `11_select_clean_images.py` | strict clean pool | detector outputs | clean candidates | unanimity/rejection rules | ambiguous → NULL, never clean | all selected pass every clean gate |
| `12_build_splits.py` | leakage-safe split | groups/manifest | split CSVs | union-find + grouped optimizer | fixed seed | zero forbidden group intersections |
| `13_fit_synthetic_distributions.py` | measure hair stats | Hossain masks+images | distribution artifact | skeleton, DT, circular stats, empirical CDF/KDE | frozen JSON/Parquet | no hand-entered hair distributions |
| `14_generate_synthetic_pairs.py` | deterministic B | split clean images + fitted dist | clean/hairy/mask/meta | Bézier/splines + supersampled rasterizer | seed/version per sample | rerun byte-identical or documented codec-normalized hash |
| `15_validate_and_report.py` | global QA/report | full dataset | frozen manifest/report | schema + leakage + figures | nonzero exit on failure | all mandatory tests green |

### File integrity

For every source file:

```text
exists
size > 0
file magic matches claimed format
Pillow Image.verify()
fresh Pillow decode
OpenCV imdecode()
width > 0
height > 0
min(width,height) >= configured threshold
channels valid
EXIF orientation readable
pixel array finite
non-degenerate dynamic range
SHA-256
canonical pixel SHA-256
```

`Image.verify()` недостаточно использовать в одиночку: после него файл декодируется заново независимым backend.

Processed RGB image:

```python
raw image
    -> apply EXIF orientation
    -> convert embedded profile to project sRGB if possible
    -> convert RGB
    -> strip EXIF/private metadata
    -> save NEW file
```

Raw file остаётся byte-identical.

### Exact duplicates

Два класса:

```text
duplicate_type = raw_exact
    sha256(file A) == sha256(file B)

duplicate_type = pixel_exact
    sha256(canonical RGB pixels A)
        ==
    sha256(canonical RGB pixels B)
```

Canonical member выбирается детерминированно:

```text
1. source with explicit patient/lesion IDs
2. authoritative original release
3. higher native resolution
4. richer metadata
5. lexicographically smallest image_uid
```

Но provenance aliases не удаляются:

```text
duplicate_group_id
canonical_image_uid
duplicate_image_uid
duplicate_type
source_dataset
reason
```

### Near-duplicate cascade

Не следует задавать произвольный `pHash <= 5` как «истину».

```mermaid
flowchart LR
    A[All canonical images] --> H[pHash + dHash + wHash retrieval]
    H --> D[DINOv2 embedding kNN]
    D --> G[SIFT/keypoint geometric verification]
    G --> R[Registration + photometric similarity]
    R --> U[Union into conservative duplicate group]
```

DINOv2 предназначен как general-purpose self-supervised visual representation и подходит для retrieval/candidate generation, а не как доказательство identity. citeturn26view1

#### Human-free threshold calibration

Сначала создаётся calibration corpus автоматически:

**Positive duplicate pairs**

```text
same original +
JPEG recompression Q 60..98
resize 0.5..1.5
crop 0..12%
rotation -5..+5 deg
gamma / exposure perturbation
small color shift
EXIF orientation transformations
```

**Negative pairs**

```text
different patient IDs where available
otherwise different lesion IDs
stratified by source/diagnosis/resolution
```

Затем:

```python
for metric in [hash_distance, dino_cosine, ransac_score, registered_ssim]:
    choose threshold on calibration only
    subject to:
        transformed-positive recall >= configured target
        negative-pair FPR <= configured target
```

**Recommended targets:**

```text
candidate retrieval recall        >= 0.999
embedding verification recall     >= 0.995
estimated negative FPR            <= 1e-5
```

Это engineering acceptance targets, а не published universal performance.

Если candidate pair остаётся ambiguous, policy не требует ручного просмотра:

```text
ambiguous = conservative SAME SPLIT GROUP
```

Ложное объединение немного уменьшит effective sample size, но не создаст test leakage.

### Cross-dataset duplicates

Особые правила:

```text
Hossain ISIC filename
        -> original ISIC image ID
        -> forced same source-image group

HAM lesion_id
        -> all views same split group

ISIC2019 BCN/HAM/MSK provenance
        -> never counted as independent source

MILK10k previous-ISIC identifier
        -> explicit cross-source edge when provided

DERM12345 in Harvard and same DERM12345 in ISIC
        -> one logical source, not two domains
```

ISIC 2019 официально перечисляет BCN_20000, HAM10000 и MSK как составляющие aggregate training data. citeturn18search0 MILK10k специально публикует previous-ISIC identifier, когда dermoscopic image того же lesion ранее уже был включён в ISIC. citeturn21search2

### Patient / lesion leakage without reliable IDs

Hierarchy:

```text
patient ID
    ↓ if unavailable
lesion ID / case ID
    ↓
explicit source crosswalk
    ↓
exact duplicate group
    ↓
near-duplicate / same-lesion visual cluster
    ↓
suspected acquisition-series group
    ↓
image-level only + limitation flag
```

Filename patterns сами по себе **не должны превращаться в patient ID**. Они могут создавать `suspected_series_group` только в комбинации с acquisition metadata/visual similarity.

Visual similarity не позволяет надёжно установить, что два разных lesions принадлежат одному человеку. Поэтому при отсутствии real patient ID Dataset Card обязан писать:

```text
patient leakage could not be ruled out for this source
```

а не:

```text
patient-independent split
```

### Graph-based split unit

```python
G = graph()

add_edges(same_patient)
add_edges(same_lesion)
add_edges(raw_exact)
add_edges(pixel_exact)
add_edges(near_duplicate)
add_edges(explicit_cross_source_same_image)
add_edges(conservative_same_series)

split_group_uid = connected_component(G)
```

**Нельзя** сначала stratify images, а затем «чинить» leakage.

### Automatic hair pipeline

DullRazor служит историческим morphology-based baseline; Frangi filter — multiscale line/vessel enhancement; SAM2 — promptable segmentation model, который принимает points/boxes/masks, поэтому в полностью автоматическом pipeline он может работать только после программного создания prompts. citeturn9search0turn24view10turn24view13 SAM2 демонстрирует сильные general-purpose segmentation capabilities, но это не hair-specific model и hair precision/recall для дерматоскопии из его общей публикации получить нельзя. citeturn26view2

| Component | Algorithm | Libraries | Expected P/R on dermoscopic hair | Failure modes | Role |
|---|---|---|---|---|---|
| Black-hat | multiscale closing − image on L*/green | OpenCV | **UNKNOWN** | vessels, dark pigment, rulers; poor light hair | dark-hair candidate |
| White-hat | image − opening, multiscale | OpenCV | **UNKNOWN** | glare, white structures | light/gray hair candidate |
| Frangi/Sato | Hessian line response | scikit-image | **UNKNOWN** | vessels, pigment lines | line prior |
| DullRazor-inspired | morphology + connected line filtering | OpenCV | paper-specific only; target **UNKNOWN** | thin/light hair, lesion edges | classical baseline |
| Learned hair segmenter | train on public 500 masks | PyTorch | measured during build | source shift, rare light hair | main probability map |
| SAM2 refine | automatic positive/negative prompts | official SAM2/PyTorch | hair-specific **UNKNOWN** | thin structures fragmented; prompt-sensitive | refinement only |
| DINOv2 | patch embedding consistency | PyTorch/timm/official model | segmentation P/R not applicable | semantic similarity ≠ hair | uncertainty/OOD |
| Ensemble calibrator | combine model + morphology scores | sklearn | measured on frozen reference set | inherits source bias | final mask/confidence |

### Reference split and automatic calibration

First run duplicate/grouping on the 500 public masks, then freeze:

```text
reference_train = 300
reference_val   = 100
reference_test  = 100
```

No random image-level splitting across detected near-duplicate groups.

Training:

```text
300 public masks
  -> hair segmentation support model
```

Threshold fitting:

```text
100 validation masks
  -> fit ensemble/calibration
  -> determine T_low / T_high
```

Final audit:

```text
100 untouched public masks
  -> Dice
  -> IoU
  -> pixel precision
  -> pixel recall
  -> mask-area calibration
```

No threshold may be retuned after viewing `reference_test`.

For candidate pixels:

```python
features = [
    learned_logit,
    blackhat_score,
    whitehat_score,
    frangi_score,
    local_contrast,
    component_linearity,
    component_length,
]

# Fit only on reference_train/val.
p_hair = calibrated_ensemble(features)
```

Do not hard-code arbitrary weights such as `0.5 CNN + 0.3 morphology`.

### Automatic SAM2 refinement

SAM2 accepts click, box and mask prompts. citeturn24view13 Programmatically derive them:

```python
for component in base_high_confidence_mask:
    positive_points = sample_points(component_skeleton)
    negative_points = sample_ring(component_bbox, outside=component)

    sam_mask = sam2(
        image,
        point_prompts=positive_points + negative_points,
        mask_prompt=base_component
    )

    if topology_consistent(sam_mask, base_component) \
       and calibrated_score_improves(sam_mask):
        accept_refinement()
    else:
        keep_base_component()
```

SAM2 никогда не является единственным источником hair ground truth.

### Pseudo-label confidence

```text
pseudo_high:
    calibrated component confidence >= T_high
    detector agreement >= configured gate
    no severe artifact conflict
    OOD score acceptable

pseudo_medium:
    hair likely, mask uncertain

pseudo_low:
    weak line evidence / strong disagreement

none:
    no mask
```

Only `pseudo_high` входит в real-hair training mask subset.

`pseudo_medium/low` можно сохранять для future active learning, но не использовать как GT.

### Clean-image selection

Наиболее опасная ошибка — считать:

```text
automatic model found nothing
        =>
image is definitely hair-free
```

Это особенно неверно для blond/white/thin hairs.

**RECOMMENDATION: high-confidence clean requires unanimity.**

```python
is_clean = (
    learned_hair_fraction < clean_learned_threshold
    and dark_line_response < clean_dark_threshold
    and light_line_response < clean_light_threshold
    and long_line_component_count == 0
    and ensemble_disagreement < clean_disagreement_threshold
    and not ood_for_hair_detector
)
```

Thresholds выводятся из false-positive distributions на public reference backgrounds и calibration stress tests.

Manifest:

```text
has_hair = False
clean_confidence = ...
clean_selection_version = ...
```

Image with disagreement:

```text
has_hair = NULL
```

не попадает в B.

### Procedural vs real-hair compositing

| Property | Procedural | Real hair patches |
|---|---|---|
| Ground-truth mask | exact | exact after compositing |
| Variation | effectively unbounded | donor-limited |
| Source skin leakage | none | possible |
| License complexity | lower | higher |
| Natural strand texture | must model | naturally preserved |
| Reproducibility | excellent | excellent if donor legal |
| Recommended v1 | **YES** | NO as primary |

SHD demonstrates the real-patch approach, including manual extraction of hairs and compositing onto clean ISIC images, but its current agreement prevents reuse for derivative generation. citeturn26view0 Jütte et al. provides a procedural synthetic-hair benchmark precedent, but v1 should fit its own distributions rather than copy paper parameters without evidence that they represent the target source distribution. citeturn24view8turn15search2

### Synthetic parameter measurement

No numerical distributions are hard-coded before `13_fit_synthetic_distributions.py`.

| Parameter | Measurement from real public masks |
|---|---|
| `mask_fraction` | hair pixels / valid FOV |
| component count | connected-component analysis |
| strand length proxy | skeleton graph geodesic |
| width | `2 × distance_transform(mask)` sampled along skeleton |
| width variation | width profile along skeleton |
| orientation | local skeleton tangent |
| curvature | tangent-angle derivative |
| crossings | skeleton graph degree / branch points |
| edge softness | image intensity profile normal to mask boundary |
| dark/light contrast | `ΔL*` vs local background ring |
| chroma contrast | `Δa*`, `Δb*` |
| opacity proxy | normalized hair-background contrast |
| location | FOV-normalized coordinates |
| lesion crossing | only where reliable lesion mask exists |

Output:

```text
configs/generated/hair_distributions_v1.json
reports/tables/hair_parameter_quantiles.csv
```

`UNKNOWN` until build executes means **UNKNOWN**, not a placeholder for a guessed constant.

### Severity

For real/public masks:

```text
S0 = no accepted hair
S1 = positive mask fraction <= q25
S2 = q25 < fraction <= q50
S3 = q50 < fraction <= q75
S4 = > q75, with generator capped near q99
```

Thresholds are measured on the frozen reference distribution.

Synthetic test set should deliberately be approximately balanced across S1–S4 even if real prevalence is unequal: benchmark severity balance and natural prevalence are different concepts.

### Generator

```python
def make_pair(clean_uid: str, variant_idx: int, version: str):
    seed = stable_uint64(
        f"{clean_uid}|{variant_idx}|{version}"
    )
    rng = np.random.default_rng(seed)

    params = distributions.sample(rng)

    strands = []
    for _ in range(params.strand_count):
        spline = sample_bezier_or_bspline(
            rng=rng,
            length=params.length_dist.sample(rng),
            curvature=params.curvature_dist.sample(rng),
            orientation=params.orientation_dist.sample(rng),
        )
        strands.append(spline)

    # Render at 4x or 8x for thin-line antialiasing.
    alpha_hi = rasterize_supersampled(
        strands,
        width_profiles=params.width_profiles,
    )

    alpha = downsample_area(alpha_hi)
    rgb_hair = sample_relative_lab_contrast(clean, params, rng)

    hairy = linear_light_alpha_composite(
        clean,
        rgb_hair,
        alpha,
    )

    binary_mask = alpha > MASK_EPSILON

    return clean, hairy, binary_mask, alpha, metadata
```

Image compositing следует выполнять после sRGB→linear-light conversion, а затем возвращать результат в sRGB; mask сохраняется независимо от RGB blending.

### Synthetic sample structure

```text
synthetic/<version>/
    hairy/<synthetic_uid>.png
    masks/<synthetic_uid>.png
    alpha/<synthetic_uid>.npz

master manifest:
    synthetic_uid
    clean_source_uid
    random_seed
    generator_version
    severity
    strand_count
    mask_fraction
    mean_width
    median_length
    curvature_stat
    color_contrast
    split
```

Binary mask:

```text
dtype = uint8
background = 0
hair = 255
```

`ignore` class для synthetic mask не нужен, поскольку corruption известна точно.

### Split protocol

**SIIM-ISIC 2020 source groups:**

```text
70% train
15% validation
15% internal_test
```

Порядок приоритетов:

```text
1. patient isolation
2. lesion isolation
3. exact/near-duplicate group isolation
4. source/acquisition balance
5. hair-density balance
6. diagnosis balance
```

Нельзя пожертвовать patient isolation для более красивой diagnosis histogram.

**Critical synthetic policy:**

```text
WRONG:
clean image
    -> generate 10 variants
    -> randomly split variants

RIGHT:
clean source patient/lesion groups
    -> train / val / test
    -> generate variants inside each frozen split
```

Test set после v1 freeze immutable:

```text
splits/train.csv
splits/val.csv
splits/internal_test.csv
splits/external_test.csv
```

### External test

**DERM12345** — основной выбор. Он содержит 12,345 dermoscopic JPEGs от 1,627 пациентов, собранных в нескольких учреждениях Турции с разными acquisition systems; metadata содержит unique image ID, patient ID, image type и license. citeturn17view2 Это существенно лучше для domain test, чем HAM10000 или BCN20000, которые тесно переплетены с legacy ISIC challenges.

Target:

```text
800 high-confidence hair-positive DERM12345 images
```

с patient grouping и распределением по:

```text
S1 / S2 / S3 / S4
dark / light / mixed
hair crossing central region
resolution/device/source
```

Но фактическое число hair-positive DERM12345 **UNKNOWN до screening**. Acceptance для recommended tier:

```text
>= 800 pseudo-high hair-positive external images
```

Если меньше:

```text
use all available pseudo-high
report exact count
recommended tier external target = not met
```

Никакого снижения confidence threshold.

На external real images:

```text
PSNR = NOT APPLICABLE
SSIM = NOT APPLICABLE
LPIPS against nonexistent clean = NOT APPLICABLE
Dice against pseudo-mask = NOT independent ground truth
```

## QA, validation, statistics, documentation and governance

### Dataset validation command

```bash
python scripts/data/15_validate_and_report.py \
    --manifest manifests/master_private_v1.parquet \
    --splits-dir splits/ \
    --strict
```

Любой critical failure возвращает non-zero exit code.

### Mandatory assertions

```python
assert all_files_exist()
assert all_images_decode()
assert all_raw_sha256_match()

assert all_mask_paths_exist_where_declared()
assert image_mask_shapes_match()
assert masks_are_binary_0_255()

assert no_raw_exact_across_splits()
assert no_pixel_exact_across_splits()
assert no_near_duplicate_group_across_splits()

assert no_patient_group_across_splits()
assert no_lesion_group_across_splits()

assert all_splits_are_valid()

assert all_synthetic_targets_exist()
assert all_synthetic_masks_exist()
assert all_synthetic_shapes_match()

assert synthetic_clean_source_is_same_split()
assert synthetic_seed_unique_per_clean_variant()

assert external_source_not_in_training()
assert reference_test_not_used_for_threshold_tuning()

assert raw_tree_is_immutable()
assert required_license_fields_complete()
```

### Unit / integration tests

| Test | Purpose |
|---|---|
| `test_image_loading` | every fixture decodes identically through expected pipeline |
| `test_manifest_schema` | Arrow schema and enums exact |
| `test_hash_uniqueness` | hashes reproducible |
| `test_pixel_hash_orientation` | EXIF-equivalent images canonicalize correctly |
| `test_duplicate_groups` | union-find deterministic |
| `test_patient_split_integrity` | no patient group crosses train/held-out |
| `test_lesion_split_integrity` | no lesion crosses splits |
| `test_near_duplicate_split_integrity` | no visual group crosses split |
| `test_cross_source_mapping` | Hossain/ISIC mapping preserved |
| `test_mask_binary` | values exactly `{0,255}` |
| `test_mask_dimensions` | same H×W as image |
| `test_pseudo_mask_provenance` | model/config hashes stored |
| `test_synthetic_pair_alignment` | changed pixels are covered by synthetic mask |
| `test_synthetic_seed_determinism` | same seed produces same output |
| `test_synthetic_split_integrity` | clean parent and variants same split |
| `test_external_source_isolation` | DERM12345 absent from upstream training |
| `test_license_gate` | forbidden source cannot enter distributable package |
| `test_dataset_reproducibility` | same source snapshot/config/commit gives same manifest content hash |
| `test_frozen_test_manifest_hash` | test CSV content hash unchanged in v1 patch release |

### Annotation-free QA

Baseline pipeline uses **zero manual review**.

Automatic mask QA metrics:

```text
reference-test Dice / IoU
pixel precision / recall
component-length distribution
mask-fraction distribution
mask topology
ensemble disagreement
SAM2/base agreement
model entropy
DINO OOD score
source-specific coverage
colour/thickness coverage
```

For `pseudo_high`, recommended acceptance gate:

```text
lower 95% bootstrap CI of pixel precision >= 0.90
AND usable pseudo-high coverage >= 30% of predicted positives
```

Если это условие не достигается на public reference test:

```text
pseudo_high status may not be emitted
```

до исправления pipeline.

Этот threshold — проектное quality requirement, а не утверждение о published performance.

### Optional human review

Optional governance-only sampling:

```text
50 random images/source
50 pseudo-high
50 high-confidence clean
50 dense/light-hair
50 near-duplicate groups
```

но результат **не входит** в annotation, threshold tuning или build dependency. Базовая версия остаётся воспроизводимой при `human_review_count=0`.

### Dataset statistics

Обязательно рассчитывать:

**Source / identity**

```text
total images
included/excluded
patients known
lesions known
unknown-patient fraction
unknown-lesion fraction
source distribution
diagnosis distribution
license distribution
```

**Image**

```text
width / height
aspect ratio
megapixels
format
file size
decode failures
FOV fraction
```

**Hair**

```text
hair-positive / clean / ambiguous
hair_score
S0..S4
mask fraction
thickness
dark/light/mixed
component count
skeleton length
curvature
orientation entropy
hair_crosses_lesion availability
```

**Artifacts**

```text
ruler
marker
bubble
border
reflection
vessel-like line response
```

**Duplicates**

```text
raw exact groups
pixel exact groups
near duplicate groups
cross-source groups
group sizes
pairs prevented from crossing split
```

**Split**

```text
images
patients
lesions
sources
diagnoses
hair severity
resolution
license
```

### Automated visualizations

```text
random_grid.png
hair_positive_grid.png
high_conf_clean_grid.png
dense_hair_grid.png
light_hair_grid.png
thin_hair_grid.png
mask_overlay_grid.png
source_grid.png
external_grid.png
exact_duplicate_examples.png
near_duplicate_examples.png
synthetic_severity_grid.png
synthetic_clean_hairy_mask_grid.png
```

Plus distributions:

```text
hair_density_histogram
mask_fraction_histogram
image_resolution_histogram
source_by_split
diagnosis_by_split
license_by_source
duplicate_group_size
pseudo_mask_confidence
clean_confidence
synthetic_real_parameter_overlay
```

Последний график особенно важен:

```text
real reference distribution
vs
generated synthetic distribution
```

для width, length, curvature, mask fraction и colour contrast.

### Privacy and metadata

DERM12345 authors state that released data were anonymized; nevertheless, public medical data should not автоматически считаться допустимыми к произвольной повторной передаче. citeturn17view2

Recommended architecture:

```text
master_private_v1.parquet:
    source_patient_id
    source_lesion_id
    all provenance

master_public_v1.parquet:
    patient_group_uid
    lesion_group_uid
    no unnecessary private metadata
```

Hash:

```python
patient_group_uid = HMAC_SHA256(
    project_secret,
    f"{source_namespace}|{source_patient_id}"
)
```

Не использовать plain SHA256(patient_id): небольшой ID space может позволить dictionary recovery.

Processed export:

```text
remove EXIF GPS
remove free-form comments
remove camera serial if unnecessary
remove acquisition filenames containing identifiers
preserve whitelisted scientific metadata
```

Patient/lesion grouping сохраняется через internal HMAC IDs.

### Provenance chain

Для любого UID должен работать:

```bash
python scripts/show_provenance.py --uid <UID>
```

и печатать:

```text
source dataset
source collection
original ID
source URL
download date
raw SHA256
license
terms snapshot SHA
patient/lesion group
transform chain
pseudo-label pipeline version
mask model SHA
synthetic clean parent
generator version
random seed
split
dataset version
git commit
```

### Dataset versioning

```text
1.0.0
first frozen composition + test sets

1.0.1
metadata/report correction only;
same image/split hashes

1.1.0
additional pseudo labels or non-test annotations;
test unchanged

2.0.0
source composition or train/val/test membership changed
```

Manifest root metadata:

```text
dataset_version
build_date_utc
build_git_commit
environment_lock_sha256
source_registry_sha256
source_versions
split_manifest_sha256
reference_test_sha256
generator_version
```

### Dataset Card template

```markdown
# Dataset Card

## Purpose
## Scope and non-goals
## Dataset architecture: R / A / B / C
## Source datasets
## Source URLs and frozen versions
## Licensing matrix
## Redistribution policy
## Acquisition procedure
## Inclusion criteria
## Exclusion criteria
## Integrity validation
## Exact duplicate detection
## Near-duplicate detection
## Cross-source overlap
## Patient and lesion grouping
## Leakage limitations
## Hair pseudo-label methodology
## Public reference masks
## Hair taxonomy
## Artifact taxonomy
## Automatic QA
## Clean-image selection
## Synthetic hair generator
## Synthetic parameter fitting
## Synthetic benchmark structure
## Split methodology
## Frozen test policy
## External test methodology
## Dataset statistics
## Source/device biases
## Pseudo-label biases
## Synthetic-to-real domain gap
## Known limitations
## Intended use
## Unsupported use
## Privacy
## Licensing / redistribution
## Versioning
## Reproduction
## Source hashes
## References
```

### Required report tables

**Table 1 — Source datasets**

```text
source
images
patients
lesions
modality
role
```

**Table 2 — License matrix**

```text
source
license
commercial
derivative
redistribution
transfer
evidence_url
```

**Table 3 — Filtering**

```text
source
initial
download_failed
corrupted
non_dermoscopy
low_resolution
license_excluded
raw_exact_aliases
near_duplicate_aliases
ambiguous
final
```

**Table 4 — Composition**

```text
R / A / B / C
```

**Table 5 — Split composition**

```text
train / val / internal_test / external_test
images / patient_groups / lesions
```

**Table 6 — Hair distribution**

```text
S0..S4
colour
thickness
mask area
```

**Table 7 — Automatic annotation statistics**

```text
reference
pseudo_high
pseudo_medium
pseudo_low
clean
```

**Table 8 — Cross-dataset duplicates**

```text
source A
source B
raw exact
pixel exact
near duplicate
explicit source mapping
```

**Table 9 — Known limitations**

```text
limitation
affected subset
impact
mitigation
```

### Required figures

```text
Figure 1  dataset construction pipeline
Figure 2  source examples
Figure 3  automatic hair taxonomy
Figure 4  public and pseudo mask examples
Figure 5  hair-density distribution
Figure 6  resolution distribution
Figure 7  source distribution across splits
Figure 8  synthetic clean/hairy/mask examples
Figure 9  duplicate and near-duplicate examples
Figure 10 real-vs-synthetic parameter distributions
```

## Intern implementation roadmap

### Timeline

The estimates are **engineering-hour recommendations**, excluding passive large-file transfer time and GPU runtime.

```mermaid
gantt
    title Dataset v1 engineering roadmap
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section Sources
    Research freeze             :p0, 2026-08-17, 1d
    Source acquisition          :p1, after p0, 1d

    section Core QC
    Integrity validation        :p2, after p1, 1d
    Metadata normalization      :p3, after p2, 1d
    Duplicate analysis          :p4, after p3, 3d

    section Hair automation
    Hair screening              :p5, after p4, 2d
    Automatic pseudo-masks      :p6, after p5, 2d
    Automatic QA                :p7, after p6, 1d
    Clean selection             :p8, after p7, 1d

    section Synthetic benchmark
    Generator & distributions   :p9, after p8, 3d
    Grouped splits              :p10, after p4, 1d

    section Freeze
    Global validation           :p11, after p9, 2d
    Dataset freeze              :p12, after p11, 1d
    Dataset Card & report       :p13, after p12, 2d
```

### Backlog

| Task | Objective + exact actions | Input | Output | Acceptance criteria | Dependencies | Est. | Common pitfalls |
|---|---|---|---|---|---|---:|---|
| **D0 — Research freeze** | Populate `sources.yaml`; save official source/terms pages; assign source version, DOI, access strategy, license status; mark UNKNOWN explicitly | report + official sources | `sources.yaml`, snapshots, source SHA | selected sources have official evidence; no Kaggle-only source | none | 6 h | copying a secondary license; confusing Archive collection with original dataset |
| **D1 — Source acquisition** | Implement adapters; resumable download; `.part` + atomic rename; save HTTP headers, bundle hash, timestamp | source registry | `data/raw/*`, receipts | all expected payloads exist; failed download count 0 after retries | D0 | 8 h | dynamic URL silently changed; not pinning version |
| **D2 — Integrity validation** | enumerate; file magic; zero-byte; JPEG/PNG/DICOM decode; dimensions; channel; EXIF; SHA | raw | validation Parquet | every included file decodes twice; raw SHA populated | D1 | 8 h | modifying raw while fixing EXIF |
| **D3 — Metadata normalization** | map source schemas; namespace IDs; normalize diagnosis; modality; license; retain originals | metadata | source manifests + master draft | no ID collisions; UNKNOWN preserved | D2 | 8 h | replacing missing ID with filename and pretending it is patient ID |
| **D4 — Duplicate graph** | raw SHA; pixel SHA; perceptual hashes; DINO embeddings; calibration pair generation; geometric verifier; union-find | validated images | duplicate edges/groups/report | known 2020 425 list reconciled; no unresolved cross-source exact duplicates | D3 | 16 h | arbitrary thresholds; comparing resized models only |
| **D5 — Hair support model** | map Hossain IDs; dedup; split 300/100/100 by groups; train project-owned segmenter; freeze checkpoint | Hossain masks | checkpoint + reference splits | test subset untouched by fitting; model SHA saved | D4 | 14 h | leakage between Hossain reference and source images |
| **D6 — Automatic pseudo-annotation** | classical responses; learned probability; calibration; auto SAM2 refinement; emit high/medium/low | real pool | pseudo masks + confidence | binary/dimension valid; every mask reproducible | D5 | 14 h | treating SAM as GT; deleting uncertainty |
| **D7 — Automated annotation QA** | run reference test; bootstrap P/R/Dice/IoU; source-wise coverage; mask topology/OOD | D6 | QA report | precision gate for `pseudo_high` met or stage FAILS | D6 | 8 h | tuning after reading test results |
| **D8 — Clean selection** | unanimity clean rule; detect both dark/light hair; exclude uncertain | D6/D7 | clean manifest | no `pseudo_medium/low` enters clean subset; target count reported | D7 | 6 h | `no prediction = clean` |
| **D9 — Synthetic generator** | extract skeleton stats; fit empirical distributions; implement deterministic spline generator; render supersampled; store alpha/meta | reference masks + clean | generator + distribution file + pairs | same UID/seed reproduces target; real/synthetic stat comparison produced | D8 | 18 h | hand-picked parameter ranges; sRGB alpha errors |
| **D10 — Grouped splits** | union patient/lesion/duplicates; 70/15/15; freeze split hashes; isolate external | group graph | split CSVs | intersections all empty; external source absent train | D4 | 8 h | synth before split |
| **D11 — Global validation** | integrity, license, pairing, leakage, raw immutability, report schema | all | validation JSON/HTML | all critical tests green | D9/D10 | 10 h | treating warnings as pass without recording |
| **D12 — Dataset v1 freeze** | calculate manifest/split/source hashes; tag git; make release bundle without prohibited raw images | validated build | `v1.0.0` | clean checkout reproduces manifest/split hashes | D11 | 4 h | changing frozen test after model runs |
| **D13 — Report** | render statistics/tables/figures/card; document UNKNOWN/limitations/redistribution | frozen v1 | final Dataset Card + PDF/HTML | every source, filter, split, limitation and license traceable | D12 | 8 h | publishing a single misleading global license |

Total recommended junior/middle engineering effort: roughly **126 focused engineer-hours**. This does **not** include manual annotation because it is explicitly zero.

### Script-level idempotency rule

Every script must support:

```text
same input content hash
+ same config hash
+ same code commit
=
same logical output
```

and write a sidecar:

```json
{
  "stage": "07_find_near_duplicates",
  "input_manifest_sha256": "...",
  "config_sha256": "...",
  "git_commit": "...",
  "created_at": "...",
  "output_sha256": "..."
}
```

Existing output with matching stage signature:

```text
SKIP
```

Mismatching output:

```text
FAIL unless --force-new-version
```

не overwrite.

## Risk register, Definition of Done and final technical decisions

### Risk register

| Risk | Probability | Impact | Detection | Mitigation |
|---|---|---|---|---|
| R1 license forbids redistribution | High | Critical | source audit/license gate | scripts+manifest release; no physical files |
| R2 cross-dataset duplicates | High | High | source maps + hash/DINO/geometry | connected duplicate graph |
| R3 patient leakage | Medium | Critical | ID intersections | patient-group split |
| R4 lesion leakage | High | Critical | lesion IDs + visual groups | lesion graph before split |
| R5 insufficient real hair | Medium | High | pseudo-high coverage report | full SIIM pool; tier failure instead of lower threshold |
| R6 insufficient light hair | High | Medium/High | automatic colour distribution | white-hat branch; balanced synthetic benchmark |
| R7 poor pseudo-mask quality | Medium | High | public 100-mask frozen test | calibration gate; no low-confidence labels in training |
| R8 synthetic looks unrealistic | Medium | High | real-vs-synthetic morphology statistics | empirical distribution fitting |
| R9 synthetic-real domain gap | High | High | separate real external results | never infer real performance from synthetic PSNR alone |
| R10 screening biased to dark hair | High | High | colour-stratified reference metrics | learned + white-hat + light-hair stress |
| R11 clean set has unseen hair | Medium/High | High | multi-detector disagreement | unanimity clean gate; NULL ambiguous |
| R12 external overlaps training | Medium | Critical | cross-source full cascade | remove/group all discovered overlap |
| R13 source/device bias | High | Medium/High | source/device distributions | stratified reporting, independent DERM source |
| R14 patient IDs missing in some sources | High | High | metadata completeness | do not use those sources as core leakage-sensitive training |
| R15 public 500 masks not population-representative | High | Medium | distribution comparison with full pseudo pool | use them for geometry/calibration, not prevalence estimate |
| R16 pseudo-label self-evaluation | High | Critical scientific error | metric provenance check | no Dice claim vs own pseudo-mask |
| R17 source page/license changes later | Medium | High | snapshot SHA | frozen source registry |
| R18 generator creates impossible geometry | Medium | Medium | q99 parameter + topology checks | stay within measured support |
| R19 privacy metadata leaks into export | Low/Medium | Critical | EXIF/private-field test | whitelist export + HMAC group IDs |
| R20 test set repeatedly inspected/tuned | Medium | Critical | split hash/git audit | frozen test + major version for changes |

### Definition of Done

Dataset v1 готов только если одновременно выполнено:

- [ ] Каждый source имеет canonical name, official URL, DOI/paper, access date и terms snapshot.
- [ ] Для каждого source указан license status; `UNKNOWN` не заменён предположением.
- [ ] Commercial/derivative/redistribution/transfer flags заполнены.
- [ ] Build не требует Kaggle mirror ни для одного selected source.
- [ ] Все downloads воспроизводимы или корректно останавливаются на обязательной регистрации.
- [ ] `raw/` immutable.
- [ ] Master Parquet schema проходит validation.
- [ ] Все включённые source files имеют SHA-256 и pixel SHA-256.
- [ ] Ноль undecodable included images.
- [ ] Exact duplicates сгруппированы.
- [ ] Near-duplicate thresholds получены calibration script, не вручную.
- [ ] Cross-source duplicates проверены.
- [ ] Public Hossain IDs связаны с исходными ISIC IDs.
- [ ] Patient groups не пересекают train/val/test там, где ID существуют.
- [ ] Lesion groups не пересекают splits.
- [ ] Для sources без patient ID limitation явно указан.
- [ ] Hossain reference set заморожен до обучения support model.
- [ ] Reference test не участвовал в threshold fitting.
- [ ] Все автоматически созданные masks имеют provenance/model hash/confidence.
- [ ] Собственные manual masks = **0**.
- [ ] `pseudo_high` проходит frozen precision gate.
- [ ] `pseudo_medium/low` не выдаются за GT.
- [ ] Clean subset использует multi-detector unanimity.
- [ ] Ambiguous clean candidates исключены.
- [ ] Synthetic distribution parameters вычислены из data, а не вписаны «на глаз».
- [ ] Clean split выполнен **до** synthetic generation.
- [ ] Synthetic parent и все variants принадлежат одному split.
- [ ] Synthetic generation replayable по seed.
- [ ] Synthetic binary masks идеально align с corruption.
- [ ] Internal test frozen.
- [ ] DERM12345 полностью отсутствует в training/calibration.
- [ ] Cross-source duplicate audit DERM↔training выполнен.
- [ ] Real-world Dataset Card не обещает PSNR/SSIM без GT.
- [ ] Dataset statistics и required figures автоматически сгенерированы.
- [ ] Privacy/EXIF sanitization проверен.
- [ ] Manifest и split content hashes сохранены.
- [ ] `pytest` и strict dataset validator проходят.
- [ ] Release package не содержит запрещённых source files.
- [ ] Dataset Card завершён.
- [ ] Git tag `dataset-v1.0.0` существует.
- [ ] Clean checkout + source access воспроизводит manifest, splits и synthetic samples.

### Final technical decisions

**1. Какие datasets скачать?**  
**RECOMMENDATION:** скачать SIIM-ISIC 2020 training, Hossain Hair Mask Dataset v2 и DERM12345. Для extended QA добавить MILK10k; HIBA — только после отдельного license clearance. SIIM-ISIC 2020 имеет 33,126 train images с patient/lesion metadata; Hossain — 500 public masks; DERM12345 — 12,345 images/1,627 patients. citeturn18search0turn17view1turn17view2

**2. Какие collections использовать?**  
SIIM-ISIC 2020 **training collection**; Hossain **v2 DOI 10.17632/j5ywpd2p27.2**; DERM12345 frozen Harvard Dataverse/official ISIC release. ISIC CLI documentation identifies collection ID 70 as the 2020 Challenge training set, но скрипт всё равно должен проверить это через `isic collection list` перед download. citeturn25view2

**3. Какие datasets не использовать?**  
PAD-UFES-20 — clinical smartphone, wrong modality. citeturn24view5 PH2 — слишком мал и no redistribution; не нужен core build. citeturn23search0 Derm7pt — mixed clinical/dermoscopy + dataset license NOT VERIFIED. citeturn25view0 SHD — no derivatives/no redistribution. citeturn26view0 HAM10000/BCN20000/ISIC2019 — не добавлять как независимые core sources из-за nesting/overlap. citeturn18search0

**4. Основной real-hair dataset?**  
SIIM-ISIC 2020 training → automatic screening → `pseudo_high` real-hair subset.

**5. Источник clean images?**  
Тот же SIIM-ISIC 2020, но только `high_confidence_clean` после group split. Это позволяет одинаково контролировать provenance и не вводить лишний source confound.

**6. External test?**  
DERM12345, весь source quarantined от train/calibration; target 800 hair-positive patient-grouped examples. citeturn17view2

**7. Есть ли готовые hair masks, которым можно доверять?**  
Лучший verified public источник — 500 Hossain masks. Они годятся как reference labels, но я не называю их абсолютным clinical gold standard: на landing page нет inter-rater reliability statistics. citeturn17view1

**8. Сколько изображений размечать самостоятельно?**  
**0.**

**9. Какие labels создавать?**

```text
has_hair: nullable bool
hair_score
hair_density: S0-S4
hair_thickness
hair_color
hair_crosses_lesion: nullable
hair_mask_fraction
mask confidence/status
has_ruler/marker/bubbles/border/reflection
```

Плюс numeric morphology.

**10. Какой annotation tool использовать?**  
**Никакой.** CVAT/Label Studio не входят в v1 pipeline. Existing public masks импортируются программно; новые labels создаются model/morphology pipeline.

**11. Как делать preannotation?**  
Термин лучше заменить на automatic pseudo-annotation: black-hat + white-hat + line response + support hair segmenter + automatically prompted SAM2 refinement + calibrated ensemble. SAM2 является promptable, поэтому prompts создаются программно из base components. citeturn24view13turn26view2

**12. Reviewer QA?**  
Human reviewer отсутствует. QA = frozen public reference test + bootstrap P/R/Dice/IoU + topology/disagreement/OOD gates.

**13. Как определять hair density?**  
Через `mask_fraction_fov`; S1–S4 — q25/q50/q75 positive public reference distribution. S0 — no accepted hair.

**14. Exact duplicates?**  
Raw SHA-256 + canonical decoded-pixel SHA-256.

**15. Near duplicates?**  
pHash/dHash/wHash candidate retrieval → DINOv2 nearest neighbours → SIFT/RANSAC registration → registered similarity. Final thresholds автоматически calibrруются на synthetic positive transformations и known-different patient/lesion negatives. DINOv2 используется как general visual feature extractor, не identity oracle. citeturn26view1

**16. Cross-dataset duplicates?**  
Сначала explicit source IDs/provenance, затем тот же global visual cascade на **всех** sources одновременно. ISIC2019/HAM/BCN nesting считается known overlap до visual search. citeturn18search0

**17. Как группировать patient/lesion?**  
Connected-component graph: same patient → same lesion → exact/near duplicate → explicit source mapping → conservative visual series. Visual similarity не создаёт «настоящий» patient ID.

**18. Как делать splits?**  
SIIM source groups: 70/15/15. Leakage constraints первичны, stratification вторична. DERM12345 никогда не участвует в этих proportions.

**19. Сколько в каждом split?**  
Recommended clean sources: 4,200/900/900. Real-hair target: 2,800/600/600 `pseudo_high`. Public masks: 300/100/100. External: target 800.

**20. Как создавать synthetic paired data?**  
Procedural Bézier/B-spline hair rendered supersampled, variable width/curvature/colour/softness, linear-light alpha compositing. Target = unchanged clean source; mask generated exactly by renderer.

**21. Какие synthetic parameters?**  
Никаких заранее выдуманных numeric ranges. `13_fit_synthetic_distributions.py` измеряет length, width, curvature, orientation, mask fraction, crossings, Lab contrast и edge softness по frozen public masks.

**22. Сколько variants на clean image?**  
**3 train, 1 val, 1 test.**

**23. Что включить в frozen internal test?**  
900 clean-target synthetic pairs, один variant per clean image; 600 real-hair `pseudo_high` images для qualitative/generalization analysis; 100 public-reference masks для real-hair segmentation Dice/IoU.

**24. Что включить в external test?**  
Target 800 high-confidence real-hair DERM12345 images, patient-grouped and hair-severity balanced. No restoration GT. citeturn17view2

**25. Manifest schema?**  
Parquet master schema из раздела выше; CSV export. Every row содержит provenance, source license, hashes, grouping, hair label source, synthetic parent/seed и split.

**26. Directory structure?**  
`raw/interim/processed/synthetic/annotations/manifests/splits/reports/configs/scripts/tests`, при этом raw immutable.

**27. Какие automated tests обязательны?**  
Decode, schema, hash, exact/near duplicate groups, patient leakage, lesion leakage, binary mask, dimensions, synthetic alignment, synthetic parent split, external isolation, license gate, reproducibility, frozen-test hash.

**28. Licensing/provenance?**  
Per-image/source license, `source_terms_url`, terms snapshot SHA, download timestamp, source ID, raw SHA. Default external deliverable — scripts/manifests, а не source images. ISIC explicitly requires checking each image's assigned license. citeturn25view3

**29. Dataset Card?**  
Шаблон выше, с отдельными разделами source licenses, pseudo-label methodology, cross-source overlap, leakage limitations, synthetic-real gap, unsupported metrics, version hashes и reproduction.

**30. Что стажёр передаёт после dataset phase?**

```text
dataset-v1/
    source_registry/
    configs/
    manifests/
        master_public_v1.parquet
        master_private_v1.parquet   # restricted
        duplicate_edges.parquet
        duplicate_groups.parquet
    annotations/
        public_reference/
        pseudo_masks/               # if redistribution permits
    splits/
        train.csv
        val.csv
        internal_test.csv
        external_test.csv
        reference_masks.csv
    synthetic/
        generator metadata or files where legally distributable
    models/
        automatic hair screening checkpoint + hashes
    scripts/
        00..15
    tests/
    reports/
        Dataset Card
        source audit
        license matrix
        QA report
        statistics
        figures
    uv.lock
    pyproject.toml
    Makefile
    BUILD.md
    VERSION
    RELEASE_SHA256SUMS
```

Плюс Git tag и точная команда:

```bash
make dataset-v1
```

которая из clean checkout и разрешённых upstream sources воспроизводит logical dataset, manifest, splits, pseudo-labels, synthetic pairs и отчёт.

## References

1. **International Skin Imaging Collaboration — Challenge Datasets.** Official release page for ISIC 2016–2020 and later challenges; contains counts, metadata descriptions, duplicate-list availability and challenge licenses. citeturn18search0

2. **ISIC FAQ — Data usage and licensing.** Official explanation of per-image CC0, CC BY and CC BY-NC licensing and attribution/permission requirements. citeturn25view3

3. **ISIC CLI.** Official command-line tool; current documentation includes image/metadata downloads and collection filtering; collection ID 70 example for 2020 Challenge training. citeturn25view2

4. Rotemberg V. et al. **A patient-centric dataset of images and metadata for identifying melanomas using clinical context.** *Scientific Data*, 2021. DOI: `10.1038/s41597-021-00815-z`. The official SIIM-ISIC challenge release is documented by ISIC. citeturn18search0

5. Tschandl P., Rosendahl C., Kittler H. **The HAM10000 dataset, a large collection of multi-source dermatoscopic images of common pigmented skin lesions.** *Scientific Data* 5, 180161, 2018. DOI: `10.1038/sdata.2018.161`. ISIC currently publishes a HAM10000-named collection under CC BY-NC. citeturn25view4

6. Abhishek K. et al. **Investigating the Quality of DermaMNIST and its source HAM10000.** *Scientific Data*, 2025. The analysis documents 10,015 images, 7,470 lesion IDs and previously missed visual duplicates/leakage concerns. citeturn21search1

7. Hernández-Pérez C. et al. **BCN20000: Dermoscopic Lesions in the Wild.** *Scientific Data* 11, 641, 2024. DOI: `10.1038/s41597-024-03387-w`. Current official ISIC collection reports 18,946 images. citeturn24view1

8. Kawahara J., Daneshvar S., Argenziano G., Hamarneh G. **Seven-Point Checklist and Skin Lesion Classification using Multitask Multimodal Neural Nets.** *IEEE JBHI*. DOI: `10.1109/JBHI.2018.2824327`. The author repository points to the external Derm7pt site and does not itself contain the dataset images. citeturn25view0

9. Mendonça T. et al. **PH² — A dermoscopic image database for research and benchmarking.** EMBC 2013. The official PH² site states research/education only and prohibits redistribution and commercial use. citeturn23search0turn23search1

10. Pacheco A.G.C. et al. **PAD-UFES-20: A skin lesion dataset composed of patient data and clinical images collected from smartphones.** *Data in Brief* 32, 106221, 2020. DOI: `10.1016/j.dib.2020.106221`. citeturn24view5

11. Yilmaz A. et al. **DERM12345: A Large, Multisource Dermatoscopic Skin Lesion Dataset with 40 Subclasses.** *Scientific Data* 11, 1302, 2024. DOI: `10.1038/s41597-024-04104-3`; dataset DOI `10.7910/DVN/DAXZ7P`. The data descriptor reports 12,345 images, 1,627 patients, JPEG data, patient IDs and CC BY release. citeturn17view2

12. **Hospital Italiano de Buenos Aires — Skin Lesions Images.** Official ISIC collection DOI `10.34970/587329`; current frozen collection reports 1,616 images, 1,246 lesions and 623 patients and mixes clinical with dermoscopic images. citeturn24view4

13. Tschandl P. et al. **MILK10k: A Hierarchical Multimodal Imaging-Learning Toolkit for Diagnosing Pigmented and Nonpigmented Skin Cancer and its Simulators.** *Journal of Investigative Dermatology*, 2026. DOI: `10.1016/j.jid.2025.06.1594`; official dataset DOI `10.34970/648456`. ISIC distributes 10,480 paired images and MONET concept scores including hair, vessels, gel/fluid and pen markings under CC BY-NC. citeturn21search2turn22search1

14. Hossain S.I. et al. **A skin lesion hair mask dataset with fine-grained annotations.** *Data in Brief* 48, 109249, 2023. DOI: `10.1016/j.dib.2023.109249`; Mendeley v2 DOI `10.17632/j5ywpd2p27.2`. Package contains 500 dermoscopic images and binary hair masks under CC BY 4.0. citeturn17view1turn16search1

15. **Skin Hair Dataset — SHD.** Official project page describing 77 clean base images, 84 unique hair masks and 252 generated images; current Research Use Agreement prohibits redistribution and derivative works. citeturn26view0

16. Jütte L. et al. **Advancing dermoscopy through a synthetic hair benchmark dataset and deep learning-based hair removal.** *Journal of Biomedical Optics* 29(11), 116003, 2024. DOI: `10.1117/1.JBO.29.11.116003`. Current paper availability information does not establish an openly downloadable benchmark package. citeturn24view7turn15search2

17. Lee T., Ng V., Gallagher R., Coldman A., McLean D. **DullRazor: a software approach to hair removal from images.** *Computers in Biology and Medicine* 27(6), 1997. DOI: `10.1016/S0010-4825(97)00020-6`. This is an algorithm paper; a canonical current public “DullRazor dataset” was not verified. citeturn9search0

18. Frangi A.F., Niessen W.J., Vincken K.L., Viergever M.A. **Multiscale vessel enhancement filtering.** MICCAI 1998. DOI: `10.1007/BFb0056195`. Relevant as a multiscale line/vessel response component, with vessels therefore also being an obvious hair-confounder. citeturn24view10

19. Oquab M. et al. **DINOv2: Learning Robust Visual Features without Supervision.** arXiv:2304.07193. The authors present DINOv2 as general-purpose self-supervised visual features across image and pixel-level tasks; in this design it is used for duplicate retrieval/OOD features rather than as a hair ground-truth generator. citeturn26view1

20. Ravi N. et al. **SAM 2: Segment Anything in Images and Videos.** arXiv:2408.00714. SAM2 is a promptable segmentation model and accepts point, box and mask prompts; in the proposed human-free pipeline prompts are generated from high-confidence classical/learned hair components. citeturn26view2turn24view13