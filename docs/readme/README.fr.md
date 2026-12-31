<p align="center">
  <img src="../../assets/readme/hero.svg" width="100%"
       alt="Cairensus — Moteur local, en lecture seule et à noms de code neutres pour l'audit, la planification et les playbooks multi-modèles">
</p>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="./README.tr.md">Türkçe</a> ·
  <a href="./README.fr.md"><b>Français</b></a> ·
  <a href="./README.de.md">Deutsch</a> ·
  <a href="./README.sv.md">Svenska</a> ·
  <a href="./README.ru.md">Русский</a> ·
  <a href="./README.zh.md">中文</a> ·
  <a href="./README.hi.md">हिन्दी</a>
</p>

<p align="center">
  <img alt="Version 1.0.0" src="https://img.shields.io/badge/version-1.0.0-cc785c?style=flat-square">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-141413?style=flat-square">
  <a href="../../LICENSE"><img alt="License CC BY-NC 4.0" src="https://img.shields.io/badge/license-CC%20BY--NC%204.0-6b655c?style=flat-square"></a>
</p>

**Cairensus** est une plateforme locale (**local-first**), en **lecture seule**, et à **noms de code neutres** pour l'audit de code, la planification et la génération de playbooks projet via plusieurs modèles d'IA sur un **Blackboard** partagé.

<p align="center">
  <img src="../../assets/readme/architecture.svg" width="100%"
       alt="Pipeline de consensus Blackboard en 3 phases">
</p>

## Points forts

- **Lecture seule stricte** : aucune écriture dans le dépôt cible ; les fichiers `.md`, `.planning/` et logs sont exclus.
- **Consensus strict & validation unanime** : un `DISAGREE` bloquant empêche la synthèse automatique (`deadlock_review`) ; chaque livrable exige l'approbation des pairs.
- **Gestion d'équipe en cours de session** : désactivez temporairement un modèle ayant atteint son quota sans perdre les phases précédentes.
- **Console en direct, quotas et télémétrie** : suivi temps réel des appels d'outils, tokens, remplissage de contexte (`0–100%`) et durées par phase.
- **Interface Web en 8 langues** : English, Türkçe, Français, Deutsch, Svenska, Русский, 中文 et हिन्दी.

## Démarrage rapide

```powershell
uv sync
pnpm --dir web install
pnpm --dir web run build
uv tool install --force --editable .
cairensus
```

## Licence et citation

Publié sous licence **[CC BY-NC 4.0](../../LICENSE)**. Utilisation non commerciale, académique et de recherche autorisée avec **attribution obligatoire** à **Cairensus** (`mberkanbicer`, `https://github.com/mberkanbicer/cairansus`). Voir [`CITATION.cff`](../../CITATION.cff).
