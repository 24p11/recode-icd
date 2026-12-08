# Prompt — évolution de la livraison : embarquer `cards_library_categories` (2026-12-08)

> Archive du brief RF tel que reçu le 2026-12-08 (consigne n° 9).
> Récap de session : `2026-12-08_livraison_categories.md`.

---

Évolution de la livraison : embarquer cards_library_categories dans l'archive, aux côtés de cards_library. Cadrage :

Contenu : le répertoire complet (2 097 fiches + son index.csv canonique, même double écriture que l'autre tant que la transition court).
Garde-fou d'usage, écrit avant tout : les fiches de catégories ne sont PAS des codes émissibles — le guide d'usage et LIVRAISON.md le disent explicitement (« consultation et contexte de la classification ; ne jamais tirer un code de cet index pour la génération — la liste des émissibles est cards_library/index.csv, classe emissible »). C'est le garde-fou qui évite au prochain consommateur naïf l'erreur symétrique du chapitre XX.
CONTRAT.md : le périmètre de l'archive mis à jour (les deux bibliothèques, leurs rôles respectifs) — ce commit touche un intrant de version : la version s'incrémente, rebuild complet, l'archive nouvelle porte le nouveau tampon ; c'est attendu et c'est la preuve que le mécanisme fonctionne.
Tests : l'archive contient les deux bibliothèques, chacune avec son index conforme ; le contrôle qualité couvrait déjà categories — rien à étendre, mais le rapport embarqué doit refléter les deux.
Rapport, puis push sur mon accord — et dis-moi la taille de la nouvelle archive (l'actuelle : 3,9 Mo compressés ; categories devrait ajouter ~15-20 %).
