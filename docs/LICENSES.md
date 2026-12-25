# Licenses and citations

> Research use only. Not for diagnosis.

Checked on 2026-12-25. This is our reading, not legal advice. Check the source before you reuse
anything. No images and no model weights are in this repository.

## This repository

The code is under the MIT License, see [LICENSE](../LICENSE). It does not cover the data or the models.

## Models

| Model | Code license | Weights license | Watch out |
|---|---|---|---|
| Comp2Comp, `stanford_v0.0.1` | Apache-2.0 | **AGPL-3.0** (stated on Hugging Face) | The weights have a stricter license than the code. Get advice before offering them in a product or a network service. |
| TotalSegmentator, organs, vertebrae and `vertebrae_body` | Apache-2.0 | Listed by the authors as open for any use | |
| TotalSegmentator, `tissue_types` | Apache-2.0 | Needs a license key, free for non-commercial use | Used in the evaluation only. The service does not use it. |
| MedSAM, `medsam_vit_b` | Apache-2.0 | CC BY 4.0 (stated on Zenodo, record 10689643) | |
| Segment Anything (network code for MedSAM) | Apache-2.0 | not used | |

Exact versions and checksums are in [VERSIONS.md](VERSIONS.md).

## Datasets

| Dataset | Used for | License | Verified? |
|---|---|---|---|
| SAROS labels, version 2 | Body composition | CC BY 4.0 | Yes |
| SAROS source CTs, 18 collections | Body composition, liver-fat flag | CC BY 3.0 or 4.0, listed below | Yes, from the NCI Imaging Data Commons index |
| DeepLesion | Lesion diameters | "The usage of the data set is unrestricted" (NIH FAQ) | Yes. The images came through a third-party copy that states CC BY-SA 4.0. 40 of them were compared with NIH's files and were identical |
| LIDC-IDRI | Reader disagreement | CC BY 3.0 | Yes, from the NCI Imaging Data Commons index |
| Medical Segmentation Decathlon, liver and spleen | Organ volumes | CC BY-SA 4.0 | Yes, stated in the paper |
| Pancreas-CT, two scans | Smoke test | CC BY 3.0 | Yes |

### SAROS source collections

"Selected" is the number of scans downloaded. "Scored" is the number left after the L3 checks.

| Collection | License | Selected | Scored |
|---|---|---|---|
| ACRIN-FLT-Breast | CC BY 3.0 | 20 | 17 |
| ACRIN-NSCLC-FDG-PET | CC BY 3.0 | 20 | 20 |
| Anti-PD-1_Lung | CC BY 3.0 | 12 | 12 |
| C4KC-KiTS | CC BY 3.0 | 20 | 17 |
| COVID-19-NY-SBU | CC BY 4.0 | 1 | 1 |
| CPTAC-CM | CC BY 4.0 | 1 | 1 |
| CPTAC-LUAD | CC BY 4.0 | 1 | 1 |
| CPTAC-PDA | CC BY 4.0 | 8 | 8 |
| CPTAC-UCEC | CC BY 4.0 | 20 | 18 |
| Lung-PET-CT-Dx | CC BY 4.0 | 2 | 2 |
| NSCLC Radiogenomics | CC BY 3.0 | 7 | 7 |
| Pancreas-CT | CC BY 3.0 | 20 | 13 |
| Soft-tissue-Sarcoma | CC BY 3.0 | 6 | 6 |
| TCGA-LIHC | CC BY 3.0 | 20 | 18 |
| TCGA-LUAD | CC BY 3.0 | 2 | 2 |
| TCGA-LUSC | CC BY 3.0 | 3 | 3 |
| TCGA-STAD | CC BY 3.0 | 2 | 1 |
| TCGA-UCEC | CC BY 3.0 | 1 | 1 |
| **Total** | | **166** | **148** |

## Not verified

- **`pylidc`:** GitHub does not recognise its license file as a standard one. Read it before you
  redistribute the package. This repository only lists it as a dependency.
- **Extra citation rules:** some collections ask for a paper or an acknowledgement on top of the data
  citation, for example TCGA and CPTAC. Only the data citations were collected here. Check each
  collection's page before a formal publication.

## Citations: models and methods

- **TotalSegmentator:** Wasserthal, J., Breit, H.-C., Meyer, M. T., Pradella, M., Hinck, D., Sauter, A. W., Heye, T., Boll, D. T., Cyriac, J., Yang, S., Bach, M., & Segeroth, M. (2023). TotalSegmentator: Robust Segmentation of 104 Anatomic Structures in CT Images. Radiology: Artificial Intelligence, 5(5). https://doi.org/10.1148/ryai.230024
- **MedSAM:** Ma, J., He, Y., Li, F., Han, L., You, C., & Wang, B. (2024). Segment anything in medical images. Nature Communications, 15(1). https://doi.org/10.1038/s41467-024-44824-z
- **Comp2Comp:** Blankemeier, L., et al. Comp2Comp: Open-Source Body Composition Assessment on Computed
  Tomography. https://arxiv.org/abs/2302.06568
- **Liver-fat cutoff (40 HU without contrast):** Pickhardt, P. J., Blake, G. M., Kimmel, Y., Weinstock, E., Shaanan, K., Hassid, S., Abbas, A., & Fox, M. A. (2023). Detection of Moderate Hepatic Steatosis on Portal Venous Phase Contrast-Enhanced CT: Evaluation Using an Automated Artificial Intelligence Tool. American Journal of Roentgenology, 221(6), 748–758. https://doi.org/10.2214/ajr.23.29651

## Citations: datasets

- **SAROS, paper:** Koitka, S., Baldini, G., Kroll, L., van Landeghem, N., Pollok, O. B., Haubold, J., Pelka, O., Kim, M., Kleesiek, J., Nensa, F., & Hosch, R. (2024). SAROS: A dataset for whole-body region and organ segmentation in CT imaging. Scientific Data, 11(1). https://doi.org/10.1038/s41597-024-03337-6
- **SAROS, data:** Koitka, S., Baldini, G., Kroll, L., van Landeghem, N., Haubold, J., Sung Kim, M., Kleesiek, J., Nensa, F., & Hosch, R. (2023). SAROS - A large, heterogeneous, and sparsely annotated segmentation dataset on CT imaging data (SAROS) (Version 2) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.25737/SZ96-ZG60
- **DeepLesion:** Yan, K., Wang, X., Lu, L., & Summers, R. M. (2018). DeepLesion: automated mining of large-scale lesion annotations and universal lesion detection with deep learning. Journal of Medical Imaging, 5(03), 1–11. https://doi.org/10.1117/1.jmi.5.3.036501
- **LIDC-IDRI, paper:** Armato, S. G., McLennan, G., Bidaut, L., McNitt‐Gray, M. F., Meyer, C. R., Reeves, A. P., Zhao, B., Aberle, D. R., Henschke, C. I., Hoffman, E. A., Kazerooni, E. A., MacMahon, H., van Beek, E. J. R., Yankelevitz, D., Biancardi, A. M., Bland, P. H., Brown, M. S., Engelmann, R. M., Laderach, G. E., et al. (2011). The Lung Image Database Consortium (LIDC) and Image Database Resource Initiative (IDRI): A Completed Reference Database of Lung Nodules on CT Scans. Medical Physics, 38(2), 915–931. Portico. https://doi.org/10.1118/1.3528204
- **LIDC-IDRI, data:** Armato III, Samuel G., McLennan, G., Bidaut, L., McNitt-Gray, M. F., Meyer, C. R., Reeves, A. P., Zhao, B., Aberle, D. R., Henschke, C. I., Hoffman, E. A., Kazerooni, E. A., MacMahon, H., Van Beek, E. J. R., Yankelevitz, D., Biancardi, A. M., Bland, P. H., Brown, M. S., Engelmann, R. M., Laderach, G. E., … Clarke, L. P. (2015). Data From LIDC-IDRI (Version 4) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2015.LO9QL9SX
- **Medical Segmentation Decathlon:** Antonelli, M., Reinke, A., Bakas, S., Farahani, K., Kopp-Schneider, A., Landman, B. A., Litjens, G., Menze, B., Ronneberger, O., Summers, R. M., van Ginneken, B., Bilello, M., Bilic, P., Christ, P. F., Do, R. K. G., Gollub, M. J., Heckers, S. H., Huisman, H., Jarnagin, W. R., et al. (2022). The Medical Segmentation Decathlon. Nature Communications, 13(1). https://doi.org/10.1038/s41467-022-30695-9
- **The Cancer Imaging Archive:** Clark, K., et al. (2013). The Cancer Imaging Archive (TCIA). Journal of
  Digital Imaging, 26. https://doi.org/10.1007/s10278-013-9622-7

### SAROS source collections

- **ACRIN-FLT-Breast:** Kinahan, P., Muzi, M., Bialecki, B., & Coombs, L. (2017). PHASE II STUDY OF FLUORINE-18 3'-DEOXY-3'-FLUOROTHYMIDINE (F-18-FLT) IN INVASIVE BREAST CANCER (ACRIN 6688) (Version 2) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2017.OL20ZMXG
- **ACRIN-NSCLC-FDG-PET:** Kinahan, P., Muzi, M., Bialecki, B., Herman, B., & Coombs, L. (2019). Positron Emission Tomography Pre- and Post-treatment Assessment for Locally Advanced Nonsmall Cell Lung Carcinoma (ACRIN 6668) (Version 2) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/TCIA.2019.30ILQFCL
- **Anti-PD-1_Lung:** Patnana, M., Patel, S., & Tsao, A. S. (2019). Data from Anti-PD-1 Immunotherapy Lung (Version 1) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/TCIA.2019.ZJJWB9IP
- **C4KC-KiTS:** Heller, N., Sathianathen, N., Kalapara, A., Walczak, E., Moore, K., Kaluzniak, H., Rosenberg, J., Blake, P., Rengel, Z., Oestreich, M., Dean, J., Tradewell, M., Shah, A., Tejpaul, R., Edgerton, Z., Peterson, M., Raza, S., Regmi, S., Papanikolopoulos, N., & Weight, C. (2019). C4KC KiTS Challenge Kidney Tumor Segmentation Dataset (C4KC-KiTS) (Version 3) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/TCIA.2019.IX49E8NX
- **COVID-19-NY-SBU:** Saltz, J., Saltz, M., Prasanna, P., Moffitt, R., Hajagos, J., Bremer, E., Balsamo, J., & Kurc, T. (2021). Stony Brook University COVID-19 Positive Cases (Version 1) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/TCIA.BBAG-2923
- **CPTAC-CM:** National Cancer Institute Clinical Proteomic Tumor Analysis Consortium (CPTAC). (2018). The Clinical Proteomic Tumor Analysis Consortium Cutaneous Melanoma Collection (CPTAC-CM) (Version 12) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2018.ODU24GZE
- **CPTAC-LUAD:** National Cancer Institute Clinical Proteomic Tumor Analysis Consortium (CPTAC). (2018). The Clinical Proteomic Tumor Analysis Consortium Lung Adenocarcinoma Collection (CPTAC-LUAD) (Version 13) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2018.PAT12TBS
- **CPTAC-PDA:** National Cancer Institute Clinical Proteomic Tumor Analysis Consortium (CPTAC). (2018). The Clinical Proteomic Tumor Analysis Consortium Pancreatic Ductal Adenocarcinoma Collection (CPTAC-PDA) (Version 15) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2018.SC20FO18
- **CPTAC-UCEC:** National Cancer Institute Clinical Proteomic Tumor Analysis Consortium (CPTAC). (2019). The Clinical Proteomic Tumor Analysis Consortium Uterine Corpus Endometrial Carcinoma Collection (CPTAC-UCEC) (Version 13) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2018.3R3JUISW
- **Lung-PET-CT-Dx:** Li, P., Wang, S., Li, T., Lu, J., HuangFu, Y., & Wang, D. (2020). A Large-Scale CT and PET/CT Dataset for Lung Cancer Diagnosis (Version 5) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/TCIA.2020.NNC2-0461
- **NSCLC Radiogenomics:** Bakr, S., Gevaert, O., Echegaray, S., Ayers, K., Zhou, M., Shafiq, M., Zheng, H., Zhang, W., Leung, A., Kadoch, M., Shrager, J., Quon, A., Rubin, D., Plevritis, S., & Napel, S. (2017). Data for NSCLC Radiogenomics Collection (Version 4) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2017.7HS46ERV
- **Pancreas-CT:** Roth, H., Farag, A., Turkbey, E. B., Lu, L., Liu, J., & Summers, R. M. (2016). Data From Pancreas-CT (Version 2) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.TNB1KQBU
- **Soft-tissue-Sarcoma:** Vallières, M., Freeman, C. R., Skamene, S. R., & El Naqa, I. (2015). A radiomics model from joint FDG-PET and MRI texture features for the prediction of lung metastases in soft-tissue sarcomas of the extremities (Version 1) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2015.7GO2GSKS
- **TCGA-LIHC:** Erickson, B. J., Kirk, S., Lee, Y., Bathe, O., Kearns, M., Gerdes, C., Rieger-Christ, K., & Lemmerman, J. (2016). The Cancer Genome Atlas Liver Hepatocellular Carcinoma Collection (TCGA-LIHC) (Version 5) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.IMMQW8UQ
- **TCGA-LUAD:** Albertina, B., Watson, M., Holback, C., Jarosz, R., Kirk, S., Lee, Y., Rieger-Christ, K., & Lemmerman, J. (2016). The Cancer Genome Atlas Lung Adenocarcinoma Collection (TCGA-LUAD) (Version 4) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.JGNIHEP5
- **TCGA-LUSC:** Kirk, S., Lee, Y., Kumar, P., Filippini, J., Albertina, B., Watson, M., Rieger-Christ, K., & Lemmerman, J. (2016). The Cancer Genome Atlas Lung Squamous Cell Carcinoma Collection (TCGA-LUSC) (Version 4) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.TYGKKFMQ
- **TCGA-STAD:** Lucchesi, F. R., & Aredes, N. D. (2016). The Cancer Genome Atlas Stomach Adenocarcinoma Collection (TCGA-STAD) (Version 3) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.GDHL9KIM
- **TCGA-UCEC:** Erickson, B. J., Mutch, D., Lippmann, L., & Jarosz, R. (2016). The Cancer Genome Atlas Uterine Corpus Endometrial Carcinoma Collection (TCGA-UCEC) (Version 4) [Dataset]. The Cancer Imaging Archive. https://doi.org/10.7937/K9/TCIA.2016.GKJ0ZWAC
