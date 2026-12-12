# ZÉNITH GESTION — Version 25.2

La V25.2 ajoute les badges QR personnels du personnel, le pointage par scan effectué par un responsable et les exports professionnels PDF/Word de l’annuaire avec les photos des employés.

## Changements V25.2

### Badges QR individuels et pointage par responsable
- Le Technicien ouvre **Personnel**, puis clique sur **Générer / renouveler QR** dans la ligne de l’employé.
- Le badge imprimable affiche la photo, le nom, le matricule, la fonction, le magasin et le QR personnel.
- L’employé présente son badge ; il ne scanne pas et ne confirme pas lui-même son arrivée ou son départ.
- Un Technicien, un membre de la Direction, le RH, le Gérant général ou le Gérant autorisé ouvre **Scanner QR personnel** et scanne le badge.
- L’arrivée ou le départ est déterminé automatiquement. Le responsable qui a scanné est enregistré dans l’historique.
- Le Gérant est limité aux employés de son magasin. Le renouvellement d’un badge révoque l’ancien QR.
- Une protection de 90 secondes évite qu’une lecture accidentelle répétée soit interprétée immédiatement comme le pointage inverse.

### Annuaire et impressions
- Dans **Personnel**, les boutons **Exporter PDF** et **Exporter Word** créent un annuaire professionnel en paysage.
- Chaque ligne comporte la photo réellement enregistrée, le matricule, le nom, la fonction/rôle, le magasin, le téléphone, l’e-mail et le statut.
- Les filtres appliqués à l’annuaire sont conservés dans les exports. Les droits et périmètres de magasin restent appliqués.

### Installation et migration
- La V25.2 reprend le dossier de code V25 et conserve la base de données existante.
- La migration reste additive ; les comptes, ventes, stocks, factures, historiques et photos déjà enregistrés ne sont pas supprimés.
- Faire une sauvegarde complète du dossier `data` avant la mise à jour.

## Limites de cette étape
- Le scan QR par un responsable nécessite que le serveur soit joignable. Le scan d’un badge pour un autre employé en mode hors connexion n’est pas encore intégré.
- La synchronisation locale entre plusieurs téléphones/PC d’un même magasin, puis la synchronisation automatique vers le serveur central, reste à développer et à tester. Ne pas considérer les fonctions V24 de pointage hors ligne comme une synchronisation complète des ventes, stocks, caisse ou transferts.
- Les tests automatisés du code ont été exécutés, mais il reste à faire un essai réel sur les téléphones, les caméras, les imprimantes et les exports PDF/Word du site.

---

# ZÉNITH GESTION — Historique des versions précédentes

La V22 reprend la V21 et ajoute la personnalisation de l’icône de l’application ainsi que le logo ZÉNITH en filigrane sur l’interface.

## Changements V22

### Identité visuelle du logiciel (éditeur du technicien)
- Dans « Éditeur des factures A5 », le technicien peut importer une icône PNG/JPG/WEBP ; elle apparaît sur l’écran de connexion, dans l’en-tête de l’application et comme favicon du navigateur.
- Le technicien peut importer un logo séparé pour le filigrane de fond de l’interface. L’image reste discrète, derrière le contenu, et ne bloque pas les clics.
- Réglages persistants de transparence (2 à 20 %) et de taille (120 à 600 px), avec possibilité de retirer le filigrane.
- L’icône et le filigrane sont stockés séparément du logo de facture ; ils ne changent pas les factures déjà émises.
- Nouvelle table `app_branding` créée de manière additive, sans effacer les comptes, ventes, stocks ou factures existants.

La V21 reprend la V20 et renforce le contrôle des factures, le pointage obligatoire pour tous les profils, les autorisations individuelles et la séparation des fonctions de communication clients.

## Changements V21

### Modèle officiel de facture verrouillé
- Chaque facture et proforma conserve une copie du modèle graphique et des informations d’entreprise approuvés par le technicien au moment de sa création.
- L’aperçu, le téléchargement et l’impression utilisent le même PDF officiel A5. La fiche HTML générique n’est plus proposée comme support d’impression.
- Une modification ultérieure du modèle par le technicien ne modifie pas rétroactivement les factures déjà émises.
- Les colonnes `design_snapshot` et `profile_snapshot` sont ajoutées de manière additive aux factures existantes ; les anciens documents sans copie utilisent le modèle actuellement configuré.

### Pointage pour tous les employés
- Tous les comptes actifs peuvent ouvrir le pointage et enregistrer leur arrivée puis leur départ avec leur compte personnel, y compris DIRECTION/DG et TECHNICIEN.
- Les comptes centraux peuvent pointer sur le QR du magasin où ils travaillent ce jour-là.
- Les rapports de présence continuent à inclure les profils centraux.

### Autorisations individuelles
- Le technicien peut, pour chaque employé, laisser les droits « Par défaut », autoriser ou révoquer les accès aux factures/proformas, ventes, stocks/inventaires, présence, messages clients et rapports.
- Les changements sont journalisés et prennent effet immédiatement.
- Les permissions restent subordonnées aux restrictions de sécurité explicites du système : la communication groupée aux clients reste réservée au TECHNICIEN, à la DIRECTION/DG, au RH et au CHARGÉ DE MARKETING.

### Communication clients
- Nouveau rôle CHARGÉ DE MARKETING, central et sans affectation de magasin.
- Seuls TECHNICIEN, DIRECTION/DG, RH et CHARGÉ DE MARKETING peuvent créer et traiter les files de messages clients.
- Les autres rôles peuvent consulter les clients si leur rôle le permet, mais ne peuvent pas lancer de messages groupés.

### Messages d’accès refusé et comptes désactivés
- Une action non attribuée affiche : « Merci ☺️ cette action ne t’est pas attribuée 🙏 ».
- Un compte désactivé est bloqué ; l’écran de connexion affiche un message humoristique invitant l’employé à contacter le technicien.

## Changements V20

### Factures et proformas
- Tous les PDF de facture et de proforma sont générés au format A5 portrait, y compris les documents multi-pages.
- Facture normale et proforma partagent exactement le même modèle graphique et les mêmes paramètres persistés dans `invoice_profile.design_json` ; seul le libellé et le type de document changent.
- L’éditeur propose deux aperçus : FACTURE et PROFORMA.
- Personnalisation du logo (largeur/hauteur), du nom de l’entreprise, du titre du document, du tableau, de la colonne UNITÉ et de la hauteur de l’image de pied de page.
- L’image de pied de page est dessinée bord à bord, de l’extrémité gauche à l’extrémité droite de la page A5.
- Les unités sont enregistrées sur les lignes de facture et imprimées dans le PDF.
- Les réglages sont enregistrés en base et restent actifs jusqu’à leur prochaine modification.

### Clients et WhatsApp sans API
- Le répertoire rassemble les numéros capturés sur les factures de tous les magasins via la base clients commune.
- TECHNICIEN, DIRECTION, GÉRANT GÉNÉRAL et RH peuvent sélectionner plusieurs clients et préparer une file de messages.
- Chaque lien ouvre une conversation WhatsApp individuelle avec le texte prérempli ; l’utilisateur appuie sur Envoyer puis revient marquer le destinataire comme traité pour passer au suivant.
- Aucune API WhatsApp n’est utilisée pour cette file manuelle. WhatsApp ne permet pas à un simple lien web de cocher plusieurs contacts ni de confirmer l’envoi à l’application ZÉNITH.
- Les messages de nature commerciale sont limités aux clients ayant donné leur accord marketing.

### Rôles, inventaires et historiques
- Nouveau rôle GÉRANT GÉNÉRAL : accès opérationnel aux quatre magasins.
- Nouveau rôle IGF : accès transversal aux stocks, mouvements, transferts et inventaires ; les écrans de ventes et de caisse ne lui sont pas ouverts.
- Inventaires mensuels par magasin : comptage physique, comparaison avec le stock théorique, écarts et validation par la Direction/Technicien. La validation fige le rapport mais ne corrige pas automatiquement le stock.
- Historique global filtré par périmètre d’accès : ventes/factures, entrées/sorties de stock et transferts.

### Caméra, codes-barres et sessions
- Bouton pour ouvrir la caméra arrière et lire un QR de pointage.
- Scanner QR et codes-barres EAN/UPC/Code 128 sur l’ajout d’article, la vente, l’entrée de stock et le comptage d’inventaire.
- Un code-barres déjà présent dans le catalogue identifie l’article. Un nouveau code-barres est enregistré avec l’article, mais ses informations commerciales doivent être vérifiées et complétées ; aucun service externe de catalogue produit n’est appelé.
- Le scanner utilise l’API native `BarcodeDetector` quand elle existe, avec une bibliothèque de secours chargée depuis un CDN. La caméra du navigateur nécessite HTTPS ou localhost. Sur un lien LAN HTTP, utiliser un lecteur USB/Bluetooth ou activer HTTPS.
- La connexion peut rester active jusqu’à 30 jours sur l’appareil si l’utilisateur coche « Rester connecté ». La déconnexion manuelle supprime la session.

### Migration de base de données
- Ajout de `products.barcode` et `invoice_items.unit` par migration additive, sans supprimer les enregistrements existants.
- Création des tables de files de messages et d’inventaires lors de l’initialisation.

## Limites à ne pas confondre avec des fonctions terminées
- La file WhatsApp ouvre les contacts un par un : l’envoi reste manuel. Les liens ne peuvent pas cocher tous les contacts dans WhatsApp ni cliquer sur Envoyer à la place de l’utilisateur.
- Les informations d’un produit inconnu ne sont pas extraites automatiquement d’une base mondiale : le code est scanné, puis l’utilisateur complète les données de l’article.
- La caméra mobile exige HTTPS. Un accès local `http://192.168.x.x` ne suffit généralement pas pour autoriser la caméra dans Safari/Chrome mobile.
- Le terminal Hikvision n’a pas été testé physiquement dans cette archive.
- La V21 ne réalise pas encore l’architecture multi-bases locales synchronisées hors connexion entre les quatre magasins. La base reste celle de la V19 ; cette évolution nécessite un moteur de synchronisation dédié.
- Les tests de navigateur, de téléphone, de terminal biométrique et de déploiement réel doivent encore être exécutés sur les postes de ZÉNITH. Ne pas considérer cette archive comme une certification de production.

---

# ZÉNITH GESTION — version 14 (horaires journaliers, paie et factures personnalisables)

Application web en français, indépendante de Lovable. Cette version ajoute un premier circuit commercial reliant catalogue, stocks par magasin, ventes, factures et journal de caisse.

## Démarrage sous Windows
1. Installer Python 3.11 ou plus récent depuis python.org (cocher « Add Python to PATH »).
2. Extraire le dossier `zenith_gestion`.
3. Ouvrir CMD dans ce dossier et exécuter :
   ```bat
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python app.py
   ```
4. Ouvrir `http://127.0.0.1:5000/setup` et créer le premier compte TECHNICIEN avec un mot de passe fort (12 caractères minimum).
5. Se connecter, créer les comptes employés, puis ajouter les articles dans « Articles ».

## Circuit de stock et de vente ajouté
- Catalogue avec référence SKU, désignation, catégorie, unité, prix d'achat, prix de vente et devise.
- Stocks distincts par MOBUTU I, MOBUTU II, MOBUTU III et LOMAMI.
- Entrées de stock traçables avec référence et observation.
- Une vente vérifie le stock disponible du magasin sélectionné avant validation.
- La validation d'une vente crée la facture et ses lignes, diminue le stock, inscrit les mouvements et enregistre le paiement reçu dans le journal de caisse.
- Ces opérations sont exécutées dans une transaction de base de données : si une étape échoue, la vente entière est annulée.
- Une facture de vente annulée par un rôle autorisé restaure les quantités vendues et conserve les mouvements de correction. Si un montant avait été encaissé, une demande de remboursement en attente est créée ; elle n'est pas comptabilisée comme sortie de caisse tant que le remboursement réel n'a pas été effectué.
- Le journal de caisse présente les encaissements enregistrés et les soldes par magasin et par devise.

## Archivage des factures
- Base SQLite persistante dans `data/zenith.db`.
- Numéro généré automatiquement par site et jour.
- Détails enregistrés dans `invoices` et `invoice_items`.
- Recherche par numéro, client/téléphone, dates et site.
- PDF téléchargeable depuis la fiche facture.
- Une facture validée n'est pas supprimée. L'annulation exige un motif et conserve la facture et son journal d'audit.
- TVA ajoutée ou incluse dans le prix affiché. Si elle est incluse, elle est extraite du montant TTC.

## Pointage QR
- Le technicien émet un secret QR par employé ; seul son condensat SHA-256 est conservé en base.
- L'API `POST /scan` reçoit `token`, `site`, `event` (`ARRIVAL` ou `DEPARTURE`) et `device_label`.
- Le kiosque de production doit être authentifié et protégé (HTTPS, appareil dédié, limitation de débit). Le QR seul ne prouve pas l'identité physique de la personne : contrôle humain recommandé.

## Sauvegarde et déploiement
La base locale est `data/zenith.db`. Arrêter l'application avant une copie manuelle de cette base. Pour une utilisation simultanée dans les quatre magasins, plusieurs appareils et une continuité en cas de panne, il faut déployer sur un serveur sécurisé avec PostgreSQL, HTTPS et sauvegardes automatiques. Cette archive est une version de développement locale, pas encore une installation multi-sites de production.

## Fonctions encore à développer
Achats fournisseurs complets, transferts inter-magasins, inventaires et ajustements contrôlés, paiements fractionnés ultérieurs, clôture journalière de caisse, demandes de remboursement avec validation de sortie, rapports PDF/Excel, RH avancé et présence QR avec borne caméra intégrée, notifications, migrations PostgreSQL et tests fonctionnels complets sur un serveur. Ne pas exploiter en production avant ces étapes et une vraie campagne de tests.

## Version 3 — catalogue enrichi et mouvements de stock
- Préchargement d'un catalogue de départ de 85 articles génériques : ordinateurs, écrans, périphériques, imprimantes, toners, encres, papier, stockage, composants, réseau, CCTV, onduleurs, accessoires, fournitures et mobilier de bureau.
- Les références du catalogue sont des références internes de départ. Le technicien peut créer manuellement les articles réels de ZÉNITH, modifier les références au moment de l'encodage en créant un article adapté, puis renseigner les prix exacts. Les prix et les stocks du catalogue initial restent à zéro pour ne pas inventer les tarifs ni les quantités de l'entreprise.
- Recherche du catalogue par référence, désignation ou catégorie.
- Dans le formulaire de vente, saisie/recherche par référence SKU (avec suggestions), affichage de la désignation, du prix et du stock disponible du magasin sélectionné.
- Depuis Stocks, ouvrir la fiche d'un article pour enregistrer une entrée ou une sortie manuelle, magasin par magasin. Toute sortie manuelle exige un motif et ne peut pas faire passer le stock sous zéro.
- Les sorties manuelles (perte, casse, usage interne) ne sont pas assimilées à une vente : elles ne créent pas de facture et ne touchent pas la caisse. Les ventes doivent être faites depuis le module Vente ; elles génèrent la facture, déduisent le stock et enregistrent le paiement dans la même transaction.
- Historique des mouvements avec date, magasin, quantité positive/négative, référence, motif et utilisateur.

## Contrôles de cette version
- Compilation Python réussie (`python -m py_compile app.py`).
- Schéma SQL exécuté en mémoire et catalogue initial chargé : 85 articles sans références en double.
- Test SQL d'une sortie de stock effectué ; le stock passe correctement de 10 à 8.
- Syntaxe des modèles HTML/Jinja contrôlée.
- Le test complet dans un navigateur et les tests multi-utilisateurs restent à effectuer sur un poste où les dépendances de l'application sont installées.


## Version 4 — fournisseurs et achats (développement)
- Répertoire des fournisseurs : raison sociale, téléphone, e-mail, adresse et identifiant fiscal/RCCM. La création du répertoire est réservée au technicien.
- Registre des achats par magasin avec numéro interne unique, numéro de facture fournisseur, devise, lignes d'articles, quantités reçues, coûts unitaires et notes.
- À la confirmation d'un achat/réception, le système archive l'achat, ajoute les lignes et augmente le stock du magasin destinataire dans une transaction SQLite unique. Si une étape échoue, l'ensemble est annulé.
- Les paiements fournisseur sont saisis séparément, avec moyen et référence. Le système interdit un paiement supérieur au solde restant, met à jour le solde de l'achat et inscrit la sortie dans le journal de caisse du magasin.
- Les historiques d'achats et de paiements sont consultables. Les achats et paiements ne sont pas effacés par les écrans de cette version.
- Le coût de chaque ligne est saisi dans la devise choisie pour l'achat (USD ou CDF) ; le coût catalogue n'est qu'une valeur indicative.

### Limites connues de la V4
- La création d'un achat correspond à une réception complète immédiate. Les commandes non encore reçues, réceptions partielles, avoirs fournisseurs, retours, taxes d'achat, pièces jointes PDF et rapprochement bancaire ne sont pas encore gérés.
- Les montants utilisent actuellement des nombres décimaux SQLite (`REAL`) et non un stockage monétaire en centimes/Decimal. Une refonte monétaire et des tests de concurrence seront nécessaires avant production.
- Le paiement fournisseur est une sortie de caisse générique de type `MANUAL_OUT` liée par description à l'achat ; le détail exact reste dans `supplier_payments`.
- La version reste locale SQLite et non multi-sites centralisée. Ne pas utiliser en production avant tests de navigateur, contrôle des accès, sauvegardes et migration vers PostgreSQL.


## Version 5 — transferts inter-magasins et identité des factures

### Personnalisation des factures (technicien uniquement)
- Écran « Facture & logo » accessible uniquement au rôle TECHNICIEN.
- Informations configurables : raison sociale, nom commercial, adresse, téléphone, e-mail, site web, RCCM, ID.NAT, NIF, numéro d'impôt, couleur principale et texte de pied de page.
- Téléversement du logo officiel PNG/JPG/WEBP, limité à 2 Mo, avec vérification de la signature réelle du fichier.
- Les informations et le logo sont intégrés aux prochains PDF de facture. La fiche de facture affiche également l'identité de l'entreprise.
- Les paramètres modifiés ne réécrivent pas les anciennes factures ni leurs montants ; la présentation PDF utilise le profil courant au moment du téléchargement.
- Les champs administratifs restent vides tant que le technicien n'a pas saisi les références officielles : aucun numéro légal n'est inventé.

### Transferts entre magasins
- Écran de transfert entre MOBUTU I, MOBUTU II, MOBUTU III et LOMAMI.
- Un transfert comporte un magasin de départ, un magasin destinataire, une ou plusieurs lignes d'articles et une quantité.
- Le stock source est vérifié avant toute écriture. Les quantités insuffisantes, les quantités nulles/négatives et les transferts vers le même magasin sont refusés.
- La validation se fait dans une transaction SQLite unique : sortie source, entrée destination, lignes du transfert et deux mouvements d'inventaire sont enregistrés ensemble. En cas d'erreur, toute l'opération est annulée.
- Le numéro de transfert est unique et l'historique affiche la référence, les magasins, la date, l'état et l'auteur. Les transferts ne génèrent ni facture de vente ni mouvement de caisse.
- Un responsable de magasin ne peut sélectionner comme origine que son propre magasin ; le technicien et la direction peuvent gérer les quatre magasins.

### Contrôles réalisés sur la V5
- Compilation syntaxique Python réussie.
- Schéma SQL complet exécuté dans une base SQLite temporaire.
- Test de transfert : 10 unités dans MOBUTU I deviennent 7 ; 3 unités sont ajoutées à LOMAMI.
- Vérification des mouvements TRANSFER_OUT et TRANSFER_IN et de l'enregistrement de la ligne de transfert.
- Test d'écriture des informations de personnalisation du profil de facture.
- Vérification du contenu de l'archive ZIP.
- Le test d'interface Flask dans un navigateur n'a pas été effectué dans cet environnement, car les dépendances Flask/ReportLab ne pouvaient pas être téléchargées. Installez les dépendances localement et réalisez les tests réels avant toute exploitation.

### Limites maintenues
La version est toujours locale SQLite. Les transferts sont validés immédiatement, sans étape distincte de réception par le magasin destinataire. Le serveur PostgreSQL centralisé, sauvegardes automatiques, tests multi-utilisateurs, rapports consolidés et déploiement HTTPS restent nécessaires avant l'utilisation simultanée des quatre sites en production.

## Version 6 — répertoire clients, campagnes WhatsApp et galerie de logos

### Répertoire clients
- Toute vente et toute facture manuelle exige désormais le nom et le numéro de téléphone du client.
- À l'enregistrement de la facture, le client est créé ou actualisé automatiquement dans le répertoire. Le numéro est normalisé au format international ; les numéros locaux RDC commençant par 0 sont convertis avec l'indicatif 243.
- Une même personne qui revient avec le même numéro est reconnue comme le même client. Ses achats sont reliés à son identifiant client dans la base.
- Coordonnées disponibles : nom, téléphone, adresse, e-mail, magasins fréquentés, date de dernier passage, nombre de factures et total facturé.
- Les utilisateurs d'un point de vente ne voient que les clients ayant fréquenté leur magasin ; technicien et direction peuvent superviser l'ensemble.

### Consentement et confidentialité
- Le numéro collecté pour une facture sert à identifier le client et ne vaut pas autorisation de publicité.
- Une case facultative séparée permet de noter l'accord explicite du client pour recevoir les communications commerciales.
- Les campagnes ciblent uniquement les clients dont `marketing_opt_in=1`.
- Le technicien peut retirer l'accord d'un client ; l'action est inscrite dans le journal d'audit. Le client est alors exclu des campagnes suivantes.

### Campagnes WhatsApp
- Le technicien peut créer une campagne avec titre interne, message et image facultative (PNG/JPG, taille maximale de requête 2 Mo).
- La campagne est d'abord sauvegardée en brouillon. Un deuxième écran demande une confirmation avant tout envoi réel.
- L'envoi utilise l'API officielle WhatsApp Business Cloud de Meta, un message individuel par numéro autorisé ; il ne s'agit pas d'un groupe WhatsApp.
- Chaque résultat est enregistré par client avec l'identifiant du message fourni par Meta ou l'erreur retournée. Les destinataires déjà acceptés lors d'une campagne partiellement échouée ne sont pas renvoyés lors d'une nouvelle tentative.
- Pour les clients hors de la fenêtre de conversation WhatsApp de 24 heures, un modèle marketing approuvé par Meta est requis. Le formulaire permet de préciser son nom et sa langue ; le modèle doit avoir une variable de corps `{{1}}`, remplacée par le message saisi. Si une image est jointe, le modèle doit prévoir un en-tête image.
- La mention « accepté par WhatsApp » signifie que l'API a accepté la requête, pas que le téléphone a confirmé la livraison ou la lecture. Les webhooks de statut de livraison/lecture restent à développer.
- Aucun message n'est envoyé sans les identifiants de configuration. Variables d'environnement à fournir par l'administrateur : `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID` et `META_WA_API_VERSION`. Ne jamais inscrire le jeton dans le code ou dans le dépôt. La configuration du compte Meta Business, du numéro émetteur et des modèles approuvés reste nécessaire.

Exemple de configuration temporaire dans CMD Windows avant `python app.py` (remplacer les valeurs par les secrets réels, ne pas partager le fichier contenant ces secrets) :

```bat
set META_WA_TOKEN=JETON_PRIVE_META
set META_WA_PHONE_NUMBER_ID=IDENTIFIANT_NUMERO_META
set META_WA_API_VERSION=VERSION_GRAPH_META_CONFIGUREE
python app.py
```

### Galerie de logos
- Le technicien peut importer plusieurs images dans la galerie et sélectionner celle qui doit apparaître sur les prochaines factures.
- Il peut aussi remplacer directement le logo actif par un nouveau fichier.
- Une image actuellement utilisée comme logo ne peut pas être supprimée avant d'avoir sélectionné une autre image.
- Formats acceptés : PNG, JPG/JPEG et WEBP ; vérification de la signature du fichier avant enregistrement.
- Les paramètres de la société, RCCM, ID.NAT, NIF, logo et pied de page restent réservés au technicien.

### Présentation
- Interface harmonisée : typographie système, navigation responsive, palette bleu institutionnel, panneaux sobres, tableaux lisibles, formulaires et états cohérents. L'identité officielle graphique de ZÉNITH pourra être affinée dès réception du logo réel.

### Contrôles de la V6
- `python -m py_compile app.py` : réussi.
- Analyse syntaxique Jinja de tous les modèles HTML : réussie.
- Schéma SQLite : création en mémoire réussie, 23 tables, contraintes de clés étrangères vérifiées.
- Test de rattachement d'une facture à un client et d'un enregistrement de livraison de campagne : réussi.
- Normalisation de numéros RDC en formats `0...`, `+243...` et `00243...` : réussie.
- Le test de lancement Flask dans le navigateur n'a pas été exécuté dans l'environnement de génération, car Flask n'y était pas installé et l'accès au gestionnaire de paquets n'était pas disponible. Installez les dépendances avec `pip install -r requirements.txt` sur le poste cible puis effectuez les tests d'acceptation avant utilisation réelle.
- La base de développement reste SQLite locale. Pour les quatre magasins simultanément, la prochaine étape de déploiement reste un serveur central sécurisé, PostgreSQL, HTTPS, sauvegardes et gestion des secrets.

### Mise à niveau depuis la V5 sans perdre les données
1. Conservez le dossier V5 intact comme sauvegarde.
2. Extrayez la V6 dans un nouveau dossier.
3. Si la V5 contient `zenith_gestion/data/zenith.db`, copiez ce fichier dans `zenith_gestion/data/zenith.db` du nouveau dossier V6 avant le premier démarrage. Ne copiez pas un fichier de base de données pendant que l'ancienne application est encore ouverte.
4. Installez les dépendances de la V6 avec `pip install -r requirements.txt`, puis démarrez `python app.py`. Les nouvelles tables clients/campagnes et le lien facture-client sont ajoutés par la migration de démarrage.
5. Vérifiez les factures, les stocks et les utilisateurs avant de commencer les ventes. Gardez la V5 jusqu'à validation complète de la V6.


## Version 7 — administration des comptes et consolidation des accès

### Administration TECHNICIEN
- Le compte TECHNICIEN peut créer les comptes DIRECTION/DG, RH, GÉRANT, MAGASINIER et VENDEUR/CAISSIER. Le rôle TECHNICIEN n'est pas attribuable depuis le formulaire des employés.
- Les rôles centraux DIRECTION et RH ne peuvent pas être affectés à un magasin. Les rôles GÉRANT, MAGASINIER et CAISSIER doivent obligatoirement être affectés à l'un des quatre magasins.
- Le technicien peut modifier le rôle et l'affectation d'un compte, activer/désactiver un compte et réinitialiser son mot de passe. Les mots de passe initiaux et réinitialisés doivent faire au moins 12 caractères.
- Il est impossible de désactiver son propre compte depuis l'écran de gestion. Le dernier compte TECHNICIEN actif ne peut pas être désactivé. La désactivation d'un employé révoque également ses QR de pointage actifs.
- Les créations, changements de rôle/magasin, réinitialisations et désactivations sont inscrits au journal d'audit.

### Protection des actions d'administration
- Les formulaires de gestion des utilisateurs et d'émission de QR incluent un jeton CSRF vérifié côté serveur.
- Le cookie de session est HttpOnly et SameSite=Lax. Pour une installation HTTPS, définir `ZENITH_HTTPS_ONLY=1` afin d'activer l'attribut Secure.
- Aucun compte ni mot de passe employé n'est précréé. Le premier compte TECHNICIEN est créé par l'assistant de configuration initiale.

### Matrice de rôles prévue dans cette version
- TECHNICIEN : administration des comptes, paramètres société/factures, galerie, campagnes et supervision.
- DIRECTION : consultation consolidée et audit.
- RH : consultation des pointages dans le périmètre central.
- GÉRANT : opérations de son point de vente selon les routes autorisées.
- MAGASINIER : opérations de stock et transferts autorisés sur son point de vente.
- CAISSIER : ventes et facturation du point de vente attribué.

### Contrôles V7 réalisés
- Compilation syntaxique Python (`py_compile`) réussie.
- Analyse et compilation Jinja des 26 modèles HTML réussies.
- Création du schéma SQLite de la V6 dans une base mémoire : 23 tables, sans erreur.
- Test de création de comptes avec affectation d'un magasin et vérification des clés étrangères.
- Rendu du nouvel écran de gestion des utilisateurs et vérification de la présence du jeton CSRF dans les cinq formulaires d'action.
- Vérification de l'intégrité de l'archive ZIP.
- Le lancement et les tests HTTP réels n'ont pas été exécutés dans l'environnement de construction : Flask n'est pas installé et l'accès réseau au dépôt de paquets est indisponible. Effectuer `pip install -r requirements.txt` sur l'ordinateur d'installation, puis valider les parcours dans le navigateur avant toute utilisation opérationnelle.

### Limites qui restent à traiter
- Les permissions sont encore basées sur des rôles fixes dans le code ; un éditeur de permissions fines par module n'est pas encore disponible.
- La base reste SQLite locale. PostgreSQL centralisé, sauvegardes automatiques externes, synchronisation hors connexion, limitation des tentatives de connexion et tests multi-utilisateurs restent des étapes obligatoires avant mise en production sur quatre sites.


## Version 8 — rapports PDF et transmission au directeur

### Adresse du directeur (technicien uniquement)
- Un écran « E-mail du directeur » est disponible uniquement au rôle TECHNICIEN.
- Le technicien peut saisir, remplacer ou effacer l'adresse e-mail de destination des rapports. Une validation de format est effectuée et chaque modification est inscrite dans le journal d'audit.
- Les gérants ne peuvent ni consulter les paramètres techniques SMTP ni modifier l'adresse de destination.

### Envoi direct depuis le compte gérant
- Le gérant ouvre « Rapports », choisit une période et clique sur « Envoyer le rapport PDF au directeur ».
- Le rapport est limité au magasin attribué au compte gérant. La direction et le technicien peuvent choisir un magasin ou produire une synthèse consolidée des quatre points de vente.
- Le PDF comprend les factures validées, les montants facturés et encaissés, les entrées/sorties de caisse, les achats fournisseurs et le détail des factures. USD et CDF sont présentés séparément, sans taux de conversion inventé.
- Chaque tentative est conservée dans `report_dispatches` avec destinataire, période, périmètre, utilisateur, date et état SENT/FAILED. Les erreurs d'envoi sont visibles dans l'historique.

### Configuration obligatoire de la messagerie
L'envoi réel nécessite un serveur SMTP autorisé. Les paramètres doivent être fournis au processus du serveur, jamais dans le code source ni dans la base de données :
- `ZENITH_SMTP_HOST` : serveur SMTP ;
- `ZENITH_SMTP_PORT` : port SMTP (587 par défaut) ;
- `ZENITH_SMTP_USERNAME` : compte expéditeur ;
- `ZENITH_SMTP_PASSWORD` : secret/mot de passe SMTP ;
- `ZENITH_SMTP_FROM` : adresse expéditeur (par défaut le nom d'utilisateur) ;
- `ZENITH_SMTP_USE_TLS` : `1` par défaut pour STARTTLS ;
- `ZENITH_SMTP_USE_SSL` : `1` uniquement si le fournisseur exige TLS implicite, généralement port 465.

Le secret SMTP est conservé dans l'environnement sécurisé du serveur et n'est jamais affiché dans l'interface. Si la configuration SMTP manque ou si le fournisseur refuse l'envoi, le rapport n'est pas marqué comme envoyé : la tentative est enregistrée en échec. Le logiciel ne simule pas l'envoi.

Exemple Windows CMD (valeurs fictives à remplacer par les paramètres fournis par le fournisseur de messagerie ; ne jamais transmettre le mot de passe) :

```bat
set ZENITH_SMTP_HOST=smtp.votre-fournisseur.cd
set ZENITH_SMTP_PORT=587
set ZENITH_SMTP_USERNAME=rapports@votre-domaine.cd
set ZENITH_SMTP_PASSWORD=SECRET_SMTP
set ZENITH_SMTP_FROM=rapports@votre-domaine.cd
set ZENITH_SMTP_USE_TLS=1
set ZENITH_SMTP_USE_SSL=0
python app.py
```

### Contrôles V8 réalisés
- Compilation syntaxique Python (`py_compile`) réussie.
- Analyse syntaxique Jinja des 28 modèles réussie.
- Schéma SQL exécuté dans une base SQLite temporaire : 25 tables, dont `report_settings` et `report_dispatches`.
- Test des requêtes de synthèse avec facture et mouvement de caisse de test : montants et nombre de factures conformes.
- Génération d'un PDF de rapport vide/de démonstration : en-tête PDF `%PDF-` vérifié.
- Test SMTP avec un faux serveur local en mémoire : destinataire et pièce jointe PDF vérifiés. Aucun e-mail réel n'a été envoyé pendant ces tests.
- Le lancement Flask et les tests HTTP dans un navigateur n'ont pas été exécutés dans l'environnement de génération, car Flask n'est pas installé et l'accès réseau au dépôt de paquets est indisponible. Le véritable envoi e-mail exige la configuration SMTP du serveur de déploiement.

### Migration depuis V7
1. Conserver le dossier V7 intact.
2. Extraire V8 dans un nouveau dossier.
3. Arrêter V7 avant de copier la base ; si `data/zenith.db` existe, la copier dans le dossier V8 au même emplacement.
4. Installer les dépendances (`pip install -r requirements.txt`) et configurer les variables SMTP sur le serveur.
5. Démarrer V8 et se connecter avec le compte TECHNICIEN pour saisir l'adresse e-mail du directeur.
6. Tester d'abord l'envoi vers une adresse interne de test, puis faire valider la réception par le directeur. Garder V7 jusqu'à cette validation.

### Limites restantes
- L'envoi dépend d'une connexion SMTP sortante autorisée par l'hébergeur et d'identifiants valides.
- Aucun e-mail réel n'a été expédié pendant les tests de développement.
- Le système reste une application locale SQLite ; pour les quatre magasins en simultané, il faudra une base PostgreSQL centrale, un serveur HTTPS, des sauvegardes externes et des tests multi-utilisateurs avant mise en production.


## Version 9 — dépenses et clôture journalière de caisse

### Dépenses de caisse
- Écran Caisse : saisie d'une dépense par magasin, catégorie, description, montant, devise, moyen de paiement et référence de justificatif.
- Une dépense crée dans une transaction SQLite un mouvement `MANUAL_OUT` et sa fiche détaillée `cash_expenses`. Si l'une des deux écritures échoue, aucune n'est conservée.
- Les dépenses sont consultables dans un registre distinct et intégrées aux sorties de caisse et aux rapports PDF par catégorie.
- Saisie autorisée au TECHNICIEN, à la DIRECTION et au GÉRANT ; un gérant ne peut agir que sur son magasin.

### Clôture de caisse
- Clôture par magasin et par devise (USD ou CDF), uniquement pour la journée courante.
- Calcul du solde théorique à partir du solde d'ouverture, des encaissements et des sorties enregistrés. Le solde d'ouverture reprend le dernier montant physique compté lors de la précédente clôture, puis ajoute les mouvements intervenus depuis.
- Comparaison avec le montant réellement compté ; l'écart positif ou négatif est conservé avec l'utilisateur, la date et l'observation.
- Une seule clôture par magasin, devise et jour. Une clôture est définitive depuis l'interface : pas de suppression ni de modification disponible.
- Des déclencheurs SQLite empêchent l'ajout, la modification ou la suppression de mouvements datés d'une caisse déjà clôturée. Les ventes, paiements fournisseurs et dépenses du jour sont donc bloqués après clôture pour cette devise et ce magasin.
- Clôture autorisée au TECHNICIEN, à la DIRECTION et au GÉRANT. Le CAISSIER peut consulter les mouvements mais ne peut ni saisir une dépense ni clôturer.

### Rapports
- Le rapport de gestion PDF inclut maintenant les dépenses par catégorie et les écarts des clôtures de caisse.
- Les montants USD et CDF restent distincts.

### Tests V9 exécutés
- `python -m py_compile app.py` : réussi.
- Analyse Jinja des modèles HTML : réussie.
- Schéma SQL exécuté en SQLite mémoire : réussi.
- Test de dépense : écriture conjointe du mouvement et du détail : réussi.
- Test de clôture : calcul du solde théorique et de l'écart : réussi.
- Test du verrou : insertion d'un mouvement après clôture refusée par le déclencheur SQL : réussi.
- Test du report de l'écart : le solde compté à la clôture précédente sert d'ouverture à la suivante : réussi.
- Génération PDF du rapport avec les nouveaux tableaux : réussie.
- Le serveur Flask et les tests HTTP réels dans un navigateur n'ont pas pu être lancés dans l'environnement de génération, car Flask n'y est pas installé. Les tests automatisés de base de données ne remplacent pas les tests navigateur et multi-utilisateurs.

### Mise à jour depuis V8
1. Garder le dossier V8 intact et arrêter l'application.
2. Extraire V9 dans un nouveau dossier.
3. Copier l'ancienne base `data/zenith.db` dans le nouveau dossier `data/` avant le premier démarrage.
4. Installer les dépendances avec `pip install -r requirements.txt`. Au premier démarrage, les nouvelles tables et déclencheurs seront créés sans effacer les tables précédentes.
5. Lancer `python app.py`, puis tester d'abord les dépenses et clôtures avec des montants fictifs sur un environnement de test.

### Limites de production
La V9 reste une application SQLite locale. Les montants sont encore stockés en `REAL` et doivent être migrés vers un type monétaire exact (centimes/Decimal) avant une comptabilité de production. Le système central PostgreSQL, le déploiement HTTPS, les sauvegardes externes, les tests de concurrence, les droits détaillés et les tests navigateur sur les quatre magasins restent obligatoires avant exploitation réelle.

## Version 10 — corrections contrôlées des clôtures

V10 ajoute un circuit de correction après clôture sans modifier ni supprimer la clôture originale :
- le TECHNICIEN, la DIRECTION ou le GÉRANT soumet une correction signée (positive ou négative) avec motif obligatoire ;
- la demande reste en attente et ne modifie aucun solde tant qu'elle n'est pas approuvée ;
- seul un compte TECHNICIEN ou DIRECTION différent du demandeur peut approuver ou rejeter ;
- l'approbation est inscrite dans l'historique d'audit et s'ajoute au solde reporté lors de la prochaine clôture ;
- le solde compté initial, l'écart initial et les décisions restent conservés.

### WhatsApp — précision sur l'envoi
Le module campagnes comprend déjà le traitement serveur via l'API officielle WhatsApp Business Cloud : création de campagne, pièce jointe image, envoi individuel aux contacts éligibles, journal des succès/échecs et identifiants de messages du fournisseur. L'envoi n'est pas déclenché par l'ouverture de WhatsApp Web. Il faut configurer `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_API_VERSION` et installer `requests`. Les destinataires sont exclusivement les clients ayant activé leur accord marketing (`marketing_opt_in=1`), et non automatiquement tout le carnet sans consentement. Pour les messages hors fenêtre de service, un modèle approuvé par Meta est requis. Une image hors fenêtre doit être compatible avec un modèle comportant un en-tête image. Le serveur doit être accessible publiquement en HTTPS pour les échanges Meta et les webhooks de statut si on veut suivre les livraisons finales.

### Tests V10 exécutés
- Compilation Python et analyse syntaxique de tous les modèles Jinja.
- Exécution du schéma SQLite sur base mémoire.
- Vérification qu'une demande en attente ne modifie pas le solde ; qu'une correction approuvée est ajoutée au solde reporté ; et que le montant compté original reste intact.
- Les tests HTTP/navigateur avec Flask ne sont pas exécutables dans l'environnement de développement actuel, car Flask/Werkzeug ne sont pas installés.

V10 reste une application SQLite locale. La migration PostgreSQL, les montants en centimes/Decimal, le déploiement HTTPS, les sauvegardes externes et les essais sur les quatre magasins restent à faire avant exploitation de production.


## Version 11 — vérification sécurisée de la connexion WhatsApp Business
- Nouvelle page TECHNICIEN « WhatsApp API » : affiche uniquement la présence ou l'absence des paramètres privés, jamais leur valeur.
- Bouton de vérification qui interroge les informations du numéro émetteur dans Meta Graph API ; ce contrôle n'envoie aucun message client.
- Les réponses d'erreur du fournisseur ne sont pas affichées afin d'éviter de divulguer des informations sensibles.
- Le jeton reste exclusivement dans l'environnement privé du serveur ; aucun formulaire web ne permet de le consulter ou de l'enregistrer dans SQLite.
- L'envoi de campagnes reste soumis à la configuration réelle Meta, au numéro validé, aux autorisations nécessaires, aux modèles approuvés et au consentement marketing des destinataires.

### Configuration Meta requise
1. Dans Meta for Developers, créer une application avec le cas d'usage WhatsApp et associer le portefeuille Meta Business / compte WhatsApp Business.
2. Ajouter et vérifier le numéro professionnel qui servira d'expéditeur.
3. Créer un utilisateur système dans les paramètres du portefeuille Meta Business, lui attribuer l'accès à l'application et au compte WhatsApp, puis générer un jeton avec `whatsapp_business_messaging` et `whatsapp_business_management`.
4. Dans les variables d'environnement privées du serveur, définir `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID` et `META_WA_API_VERSION` (format `vNN.N`). Ne jamais inscrire ces valeurs dans Git, dans une capture d'écran ou dans un message.
5. Redémarrer l'application et ouvrir « WhatsApp API » avec le compte TECHNICIEN pour vérifier la connexion.
6. Créer les modèles marketing en français dans WhatsApp Manager et attendre leur approbation avant les campagnes hors fenêtre de service.

Documentation de démarrage Meta : https://developers.facebook.com/docs/whatsapp/cloud-api/get-started

### Limites V11
La page de vérification et son code ont été ajoutés, mais aucune connexion réelle n'a pu être établie sans accès administrateur au portefeuille Meta, sans numéro WhatsApp Business validé et sans jeton privé. Aucun envoi réel n'a été testé. Les webhooks de livraison/lecture, le traitement des réponses entrantes et la configuration embarquée OAuth restent à développer.


## Version 12 — présences authentifiées et QR imprimable par magasin
- Le Technicien peut afficher et imprimer un QR commun pour MOBUTU I, MOBUTU II, MOBUTU III et LOMAMI.
- Le QR ouvre une page de pointage du magasin. L'employé doit se connecter à son propre compte avant de confirmer son arrivée ou son départ ; l'identité ne dépend donc pas d'un QR personnel partagé.
- Après connexion, le retour vers la page de pointage est conservé. Les doublons d'arrivée et les départs sans arrivée sont refusés.
- Les heures sont générées par le serveur. Les pointages distinguent QR authentifié, saisie manuelle et ancien kiosque.
- Le Technicien peut saisir manuellement une arrivée ou un départ avec une justification obligatoire. La date peut être corrigée jusqu'à 7 jours en arrière ; le système contrôle la séquence arrivée/départ et l'affectation du salarié.
- Les pointages manuels enregistrent l'auteur et la justification ; les opérations sont ajoutées au journal d'audit.
- Migration additive : les colonnes source, auteur et justification sont ajoutées à la table attendance existante sans supprimer les anciens pointages.
- `ZENITH_PUBLIC_URL` permet de fixer l'adresse encodée dans le QR. Pour un test LAN uniquement, `ZENITH_HOST=0.0.0.0` permet au serveur local d'écouter sur le réseau ; `ZENITH_PUBLIC_URL` doit être configuré avec l'IP locale du PC. Ne pas exposer le serveur Flask de développement directement sur Internet.
- Pour les quatre magasins éloignés, le QR devra pointer vers le futur hébergement HTTPS central. Un QR imprimé statique identifie le magasin mais ne prouve pas la présence physique ; une vérification humaine ou un QR rotatif sur borne sera nécessaire pour réduire la fraude.

### Contrôles V12
- Compilation Python réussie.
- Schéma SQLite V12 exécuté ; insertion d’un pointage manuel avec auteur et justification vérifiée.
- Migration additive simulée depuis l’ancienne table V11 ; les pointages historiques restent présents avec la source par défaut.
- Les 31 modèles Jinja ont été analysés avec succès ; les 4 tests de régression caisse V9/V10 passent toujours.
- Les tests navigateur, caméra réelle sur téléphone, réseau local et fonctionnement multi-utilisateurs restent à effectuer ; Flask n’est pas installé dans l’environnement de développement qui a servi à produire cette archive.


## Version 13 — rapports RH, horaires et suivi des absences

- Nouvel espace « Rapports RH » pour TECHNICIEN, DIRECTION et RH, avec filtre de dates (93 jours maximum) et filtre par magasin.
- Tableau de synthèse par employé : jours avec arrivée, retards calculés, absences à justifier et durée de travail complète enregistrée.
- Les horaires sont configurables magasin par magasin : heure de début, heure de fin, tolérance de retard et jours travaillés. Aucun horaire ou calendrier n'est présumé avant sa configuration.
- Les retards sont calculés à partir de la première arrivée du jour et de l'horaire configuré. Les durées travaillées sont additionnées par paires arrivée/départ ; une journée sans départ ne génère pas d'heures complètes fictives.
- Les absences à justifier sont signalées uniquement sur les jours ouvrés configurés, pour les employés actifs affectés au magasin, et sans arrivée enregistrée. Une absence signalée n'est pas automatiquement une sanction disciplinaire.
- RH ou Technicien peut déclarer une absence, un congé, une mission ou une indisponibilité avec motif. La déclaration est en attente jusqu'à validation ou rejet par un autre utilisateur autorisé ; l'auteur ne peut pas valider sa propre déclaration.
- Export CSV UTF-8 avec séparateur point-virgule, ouvrable dans Excel. Impression navigateur disponible.
- Migration additive : les nouvelles tables `attendance_rules` et `attendance_exceptions` sont créées au démarrage ; les anciens pointages sont conservés.

### Contrôles V13
- 12 tests automatisés réussis : 5 tests RH, 3 tests présence et 4 tests caisse.
- Compilation Python réussie.
- Schéma SQLite exécuté en mémoire : réussi.
- Analyse syntaxique des 32 modèles Jinja : réussie.
- Test du rapport RH : calcul des retards, heures travaillées, absences à justifier et congés approuvés.
- Le serveur Flask et le navigateur n'ont pas été testés dans l'environnement de génération. Les essais réels sur les quatre magasins restent nécessaires.

### Limites importantes
- Le compte TECHNICIEN peut recevoir une affectation opérationnelle à un magasin tout en conservant son administration globale ; cela permet de rattacher le technicien général à MOBUTU III pour le pointage.
- Les horaires doivent être saisis par le Technicien ou RH avant tout calcul fiable des retards et absences. Confirmer les heures et jours réellement applicables dans chaque magasin.
- Le calcul des heures se fonde sur les pointages enregistrés ; il ne remplace pas un système de paie et ne déduit pas les pauses non pointées.
- Le modèle des comptes reste à rôle principal unique : la gestion complète de plusieurs rôles simultanés pour un même utilisateur est une évolution distincte à terminer avant de l'annoncer comme disponible.
- La version reste en SQLite locale. L'accès distant multi-magasins exige encore PostgreSQL centralisé, hébergement, HTTPS, sauvegardes et tests de sécurité.

## Version 14 — horaires par jour, fiche mensuelle de présence/paie et éditeur de factures
- Horaires configurables indépendamment pour chacun des sept jours et pour chacun des quatre magasins : jour ouvrable, heure de début, heure de sortie et tolérance de retard.
- Migration automatique des anciens horaires hebdomadaires vers les jours correspondants ; l'historique des pointages est conservé.
- Fiche mensuelle imprimable en PDF et classeur Excel structuré avec synthèse, détail quotidien, calendrier des pointages et feuille de préparation de paie.
- Le classeur Excel contient des colonnes à compléter pour salaire de base, primes, retenues et avances ; le net à payer est calculé par formule. Il s'agit d'un support de préparation, pas d'un bulletin de paie légal certifié. Les règles salariales doivent être approuvées par la Direction.
- Éditeur de facture réservé au Technicien : polices disponibles, taille, couleurs, fond de page, bloc titre rouge à droite, couleurs du tableau, taux de TVA par défaut, informations complémentaires, pied de page et image de pied de page. L'aperçu se met à jour pendant l'édition.
- Le PDF présente le logo et les coordonnées de l'entreprise à gauche, le titre et les références à droite, le client, le tableau numéroté N° / DÉSIGNATION / P.U / QTÉ / P.T, puis THT / TVA / TTC, le texte de bas de page et le décor diagonal.
- Choix du document FACTURE ou FACTURE PROFORMA. Une proforma est enregistrée sans mouvement de caisse.
- Excel généré en .xlsx avec feuilles Présences mensuelles, Détail quotidien, Calendrier quotidien et Instructions paie.

### Vérifications V14
- 16 tests automatisés réussis (tests précédents et tests V14).
- Compilation Python, parsing des 32 modèles Jinja, création du schéma SQLite et migration des anciens horaires vérifiés.
- Génération réelle d'un PDF facture avec ReportLab et génération/ouverture d'un classeur Excel avec openpyxl testées.
- Le serveur Flask et l'interface navigateur ne sont pas testés dans cet environnement ; effectuer le test d'acceptation sur l'ordinateur de l'entreprise après installation.


## Version 15.0 — intégration biométrique Hikvision

- Ajout de l'écran TECHNICIEN « Biométrie Hikvision » pour configurer le terminal central DS-K1T8003MF de MOBUTU II (IP privée, port HTTP, compte administrateur).
- Test de connexion ISAPI via `/ISAPI/System/deviceInfo`.
- Envoi d'un compte employé vers le terminal via ISAPI (`/ISAPI/AccessControl/UserInfo/Record`). Le numéro d'employé du terminal correspond à l'identifiant numérique ZÉNITH.
- Le formulaire de création d'utilisateur propose l'envoi du compte au terminal si la connexion a déjà été configurée. Un nouvel envoi est également possible depuis la page Biométrie.
- Les empreintes digitales restent enregistrées sur le terminal : après création du compte, l'employé doit être enrôlé physiquement sur le lecteur avec son numéro ZÉNITH. Le logiciel ne télécharge ni ne stocke les modèles biométriques.
- Synchronisation manuelle des événements par ISAPI (`/ISAPI/AccessControl/AcsEvent?format=json`), archivage brut, déduplication, association à l'employé et transfert des événements explicitement identifiés « entrée » / « sortie » vers le registre RH.
- Les événements sans statut exploitable ou sans employé associé restent visibles comme anomalies et ne sont pas transformés arbitrairement en présence.
- Le mot de passe du terminal est chiffré avec une clé locale `data/biometric.key`. Cette clé doit être conservée dans les sauvegardes avec `data/zenith.db` ; sa perte empêche de déchiffrer le mot de passe enregistré.
- L'invite « Première utilisation ? Configurer le compte technicien » n'est désormais affichée que si aucun compte utilisateur n'existe.

### Prérequis et limites de l'intégration biométrique

1. Le poste qui exécute ZÉNITH GESTION doit joindre l'adresse IP privée du terminal sur le réseau local de MOBUTU II.
2. Activer l'accès ISAPI sur le terminal et utiliser un compte administrateur autorisé. Le pare-feu du réseau doit autoriser le port configuré.
3. Le terminal doit être configuré pour produire les statuts d'assiduité (check-in / check-out). Les libellés exacts et la disponibilité des commandes ISAPI varient selon firmware et configuration.
4. La connexion, l'envoi d'un employé et la récupération d'événements doivent être testés sur le terminal réel avant exploitation en paie. Les tests de code ne remplacent pas ce test matériel.
5. Le terminal est physiquement situé à MOBUTU II. Pour les employés affectés à un autre magasin, l'événement est rattaché au magasin d'affectation dans le rapport RH, mais il ne prouve pas leur présence physique dans ce magasin distant.
6. Les données biométriques sont sensibles : seuls les identifiants d'employés et les événements sont conservés dans ZÉNITH ; aucun gabarit d'empreinte n'est exporté.


## Partage des accès utilisateur sur WhatsApp (V16)

Lors de la création d'un compte employé, le technicien saisit son numéro WhatsApp. Après l'enregistrement, le bouton « Partager l'accès sur WhatsApp » ouvre `wa.me` avec un message prérempli contenant le lien de connexion, l'identifiant et le mot de passe initial. Aucun jeton/API WhatsApp n'est requis : le technicien vérifie le message puis appuie lui-même sur Envoyer. Les numéros RDC au format national `0…` sont convertis au format international `243…`.

Si l'application est accessible aux employés via une adresse publique ou un nom DNS, définir `ZENITH_PUBLIC_URL` avec cette adresse de base (sans slash final), par exemple `https://gestion.entreprise.cd`. À défaut, le lien est construit depuis l'adresse utilisée par le technicien dans son navigateur ; une adresse `localhost` ne sera pas accessible depuis le téléphone de l'employé. Ne pas partager les accès par WhatsApp sur un réseau ou appareil non fiable ; le mot de passe initial doit être modifié dès la première connexion.


## Version 17 — WhatsApp client et lancement en arrière-plan

- Le répertoire Clients possède un bouton « Ouvrir WhatsApp » par client. Il utilise le numéro international déjà enregistré et ouvre une conversation avec un message prérempli via wa.me. Aucun appel API ni envoi automatique : l'utilisateur vérifie et appuie sur Envoyer.
- La collecte du numéro client reste faite lors d'une vente ou d'une facture. L'accord marketing est séparé et ne doit pas être présumé.
- SQLite est configuré en mode WAL avec délai d'attente de verrouillage de 30 secondes pour améliorer les accès concurrents modestes sur un serveur central unique. La base ne doit jamais être partagée comme un fichier réseau entre les quatre PC : seul le serveur central ouvre le fichier SQLite.
- Le serveur écoute désormais sur les interfaces réseau (0.0.0.0) afin que les autres PC du même réseau puissent accéder au port 5000. L'accès distant entre villes/magasins exige un tunnel VPN ou un tunnel HTTPS sécurisé ; ne pas exposer directement le port 5000 à Internet.
- Scripts Windows fournis : `INSTALLER_ZENITH.bat`, `DEMARRER_ZENITH_SANS_FENETRE.bat`, `windows/start_zenith_hidden.vbs` et `windows/CREER_DEMARRAGE_AUTOMATIQUE.ps1`. Le script de tâche planifiée démarre l'application en arrière-plan à l'ouverture de session Windows. Le PC central doit rester allumé et connecté.

### Limites importantes avant le multi-sites réel
Cette V17 ne transforme pas encore la base SQLite locale en plateforme de production multi-sites. Pour un pilote sans budget, un seul PC central à MOBUTU II héberge l'application et la base ; les autres magasins se connectent au serveur central via un VPN/tunnel HTTPS. Ne pas copier la base sur les autres magasins et ne pas ouvrir le port 5000 sur le routeur. Un tunnel temporaire gratuit peut servir à un essai, mais son URL peut changer et il ne constitue pas une garantie de disponibilité. Un accès permanent et sécurisé nécessite de configurer le VPN/tunnel sur les deux côtés, les règles de pare-feu et un nom d'accès stable.
Avant un usage quotidien à distance, il reste impératif de réaliser des sauvegardes automatiques hors du PC central, des tests de concurrence et de restauration, un contrôle de sécurité, puis la migration vers PostgreSQL lorsque les moyens le permettront. La fermeture de la fenêtre de commande ne coupe plus le serveur si le lancement caché est utilisé ; l'arrêt ou le redémarrage du PC central, une panne électrique ou une coupure Internet interrompt toutefois le service.


## Version 18 — préparation du serveur central et diagnostic des quatre réseaux

### Améliorations techniques
- Serveur WSGI Waitress au lieu du serveur de développement Flask lorsque l’application est lancée normalement. Le serveur écoute sur toutes les interfaces du PC central pour le réseau local.
- Clé de session persistante dans `data/secret.key` : les sessions ne sont plus invalidées à chaque redémarrage du processus. Ce fichier est secret et doit être sauvegardé avec la base.
- Journaux du serveur dans `logs/server.log`.
- Sauvegarde SQLite cohérente pendant que l’application fonctionne, avec `sqlite3.Connection.backup`, contrôle d’intégrité, copie de la clé de session, de la clé biométrique et des fichiers téléversés. Les archives sont conservées 30 jours dans `data/backups`.
- Script PowerShell pour programmer le lancement du serveur à l’ouverture de session Windows et une sauvegarde chaque jour à 21 h.
- Script de diagnostic réseau à exécuter sur un ordinateur de chacun des quatre magasins. Il relève les adresses IP locales, passerelles, DNS, IP publique vue d’Internet et peut tester le port du serveur central. Il ne collecte pas de mots de passe.

### Installation recommandée sur le PC central de MOBUTU III
1. Décompresser cette version dans un dossier permanent, par exemple `C:\ZENITH_GESTION` (ne pas lancer depuis le dossier Téléchargements si on compte le déplacer ensuite).
2. Exécuter `INSTALLER_ZENITH.bat` une fois.
3. Exécuter PowerShell en tant qu’utilisateur Windows habituel et lancer : `powershell -ExecutionPolicy Bypass -File .\windows\INSTALLER_SERVEUR_ZENITH.ps1`.
4. Fermer la fenêtre de commande. À la prochaine ouverture de session Windows, le serveur démarre en arrière-plan. L’accès local est `http://127.0.0.1:5000`; depuis MOBUTU II, utiliser `http://IP-LOCALE-DU-SERVEUR:5000`.
5. Les sauvegardes automatiques sont créées dans `data\backups`. Copier périodiquement une archive sur une clé USB ou un disque externe conservé séparément.

### Connexion des sites distants : ne pas exposer directement le port 5000
MOBUTU I et LOMAMI ont leur propre Internet, mais cela ne suffit pas à les relier automatiquement. Le lien sécurisé doit être configuré entre le réseau de chaque magasin et MOBUTU III. WireGuard est une option gratuite, mais sa configuration dépend de la possibilité de joindre le routeur/PC central depuis Internet (IP publique, absence de CGNAT ou relais), des sous-réseaux locaux et des capacités du routeur. Les informations nécessaires ne sont pas connues à ce stade.

Exécuter `windows\DIAGNOSTIC_RESEAU_ZENITH.ps1` sur au moins un PC de chaque magasin et transmettre les quatre fichiers texte obtenus. Ne jamais envoyer de mot de passe Wi-Fi, d’identifiants de routeur, de clé privée VPN ou de mot de passe administrateur. Avec ces diagnostics, on pourra déterminer si le VPN direct gratuit est réalisable ou s’il faut un relais.

### Limites et précautions
- Cette version prépare et stabilise le serveur central, mais ne configure pas encore automatiquement un VPN entre les magasins : il manque les diagnostics réseau, les sous-réseaux, l’adresse WAN et les modèles de routeurs.
- Le serveur doit rester allumé, connecté et sur la session Windows prévue. Une panne électrique, l’arrêt du PC ou Internet interrompra temporairement l’accès distant.
- MOBUTU I, MOBUTU II, MOBUTU III et LOMAMI doivent tous accéder à la même application hébergée à MOBUTU III ; ne pas faire fonctionner quatre copies de la base SQLite.
- SQLite sur un serveur unique convient à un pilote limité, pas à une charge élevée multi-sites durable. La migration vers PostgreSQL, tests de concurrence, restauration, contrôle de sécurité et mécanisme de reprise restent nécessaires avant production complète.

## Version 19 — accès distant HTTPS par lien (mode économique)

### Objectif et fonctionnement
- Le PC existant de MOBUTU III reste le serveur principal et héberge la base SQLite centrale actuelle.
- Les employés de MOBUTU I, MOBUTU II, LOMAMI ou en déplacement peuvent ouvrir le lien HTTPS temporaire fourni par Cloudflare Quick Tunnel, puis se connecter avec leur identifiant et mot de passe ZÉNITH.
- Chaque utilisateur utilise la connexion Internet de son propre téléphone ou magasin pour accéder à l'application. Le PC de MOBUTU III doit également rester allumé et connecté : il héberge les données et sert l'application.
- Les données des magasins restent séparées logiquement dans la base centrale par le champ magasin et les contrôles de rôle existants. Il ne s'agit PAS de quatre bases physiques indépendantes.
- Le lien est injecté dans le partage WhatsApp de création de compte via `ZENITH_PUBLIC_URL` ou `data/public_url.txt`.
- Une limitation des tentatives de connexion est ajoutée : huit échecs par identifiant et adresse source sur une fenêtre de 15 minutes entraînent un refus temporaire.

### Démarrer l'accès distant sans acheter de domaine
1. Installer les dépendances ZÉNITH et exécuter une première fois `INSTALLER_ZENITH.bat`.
2. Sur le PC de MOBUTU III, exécuter `windows/INSTALLER_CLOUDFLARED.bat` (Windows avec winget), ou installer Cloudflared depuis la page officielle Cloudflare.
3. Lancer `windows/DEMARRER_ACCES_DISTANT.bat`.
4. Attendre l'affichage `LIEN ZENITH GESTION : https://....trycloudflare.com`.
5. Copier ce lien dans le partage WhatsApp des employés ou le leur communiquer.
6. Garder la fenêtre d'accès distant ouverte pendant toute la période d'utilisation. La fermer coupe le tunnel et l'accès distant.

### Limites importantes du tunnel gratuit
- Cloudflare Quick Tunnel génère une adresse aléatoire `trycloudflare.com` ; elle peut changer au redémarrage. Il faudra alors communiquer le nouveau lien. Ce n'est pas une adresse permanente.
- Le tunnel ne nécessite pas d'ouvrir un port sur le routeur ni de disposer d'une adresse IP publique entrante. Il nécessite toutefois une connexion Internet fonctionnelle à MOBUTU III.
- Ce mécanisme est une solution transitoire d'accès distant et de validation, pas un engagement de disponibilité professionnelle. Pour un lien fixe, il faudra ultérieurement un nom de domaine et un tunnel nommé configuré sur un compte Cloudflare.
- L'application reste protégée par ses propres comptes ZÉNITH. Utiliser des mots de passe uniques d'au moins 12 caractères, les changer après remise initiale et désactiver immédiatement les comptes inutilisés.

### Ce que V19 ne prétend PAS faire
- V19 n'implémente pas encore quatre bases locales autonomes ni un moteur de synchronisation hors connexion multi-magasin. Les opérations sont centralisées sur le PC de MOBUTU III.
- Si Internet tombe dans un magasin distant, ce magasin ne peut plus accéder à l'application jusqu'au rétablissement de sa connexion. Si le PC ou Internet de MOBUTU III tombe, l'accès distant de tous les magasins est interrompu.
- Les employés consomment leur propre forfait pour leur accès, mais le PC de MOBUTU III consomme aussi son forfait pour envoyer les pages et recevoir les opérations.
- Avant exploitation avec des données sensibles réelles, effectuer un audit de sécurité et un test complet depuis chaque site. Conserver les sauvegardes hors du PC serveur.

### Accès local
Le serveur Waitress continue d'écouter sur le réseau local lorsqu'il est lancé par `run_server.py`. L'accès local depuis un poste du même réseau peut utiliser `http://IP_LOCALE_DU_SERVEUR:5000`. Le mode tunnel distant lance le serveur sur `127.0.0.1` afin que l'application ne soit pas directement exposée sur le réseau ; les utilisateurs de ce mode utilisent le lien HTTPS public.

---

# Version 23 — reprise sur la base V19 et correction du tableau de bord

Cette version reprend le socle fonctionnel V19 et les évolutions commerciales, RH, d'inventaire, de messagerie et de personnalisation apportées ensuite. Elle corrige un défaut bloquant identifié dans les livraisons V20–V22 : le menu du tableau de bord appelait les pages « Historiques » et « Inventaires », mais les routes correspondantes n'étaient pas présentes. Les trois routes manquantes sont maintenant implémentées.

## Correctifs de la V23
- Ajout des pages et routes d'ouverture, consultation, comptage et validation des inventaires mensuels.
- Le comptage conserve le stock théorique au premier relevé ; la validation fige les écarts mais ne modifie jamais le stock automatiquement.
- Ajout de l'historique des factures/ventes, mouvements de stock et transferts, limité au périmètre des magasins autorisés. L'IGF ne reçoit pas l'historique des ventes.
- Correction du script `windows/start_zenith_hidden.vbs` : il retrouve maintenant le dossier racine du projet depuis le sous-dossier `windows`.
- Ajout de `ACTIVER_DEMARRAGE_AUTOMATIQUE.bat` pour configurer une seule fois le démarrage à l'ouverture de session Windows et la sauvegarde quotidienne à 21 h.
- Journalisation explicite des erreurs d'initialisation du serveur dans `logs/server.log`.
- Le paquet ZIP ne contient qu'un seul dossier d'application : `zenith_gestion`.

## Installation et utilisation
1. Extraire le ZIP dans un emplacement permanent du PC central.
2. Ouvrir le dossier `zenith_gestion` et lancer `INSTALLER_ZENITH.bat` une seule fois.
3. Pour démarrer immédiatement, lancer `DEMARRER_ZENITH_SANS_FENETRE.bat`.
4. Pour activer le démarrage automatique, lancer une seule fois `ACTIVER_DEMARRAGE_AUTOMATIQUE.bat`.
5. Après configuration, à chaque ouverture de session Windows, le serveur démarre en arrière-plan. Le navigateur peut accéder à `http://127.0.0.1:5000` sur le PC central.

L'installation des dépendances n'est pas à refaire à chaque démarrage. Le PC central doit rester allumé et connecté au réseau pour que les autres magasins accèdent au serveur.

## Limites techniques à conserver clairement
- La base reste SQLite locale au PC central. Cette version ne constitue pas encore une architecture PostgreSQL distribuée avec bases locales autonomes et synchronisation hors connexion entre les quatre magasins.
- Le démarrage automatique se déclenche à l'ouverture de session Windows, pas avant l'ouverture de session.
- Le test réel dans un navigateur Windows, les caméras, les lecteurs physiques et le terminal Hikvision doit être effectué sur le matériel de ZÉNITH. L'environnement de construction ici ne dispose pas de Flask/Waitress pour exécuter un test HTTP complet.


## Version 24 — nouvelles fonctions et limites connues

- Le PDF de facture applique le filigrane configuré dans l’éditeur sur chaque page. Les longues désignations, coordonnées client et informations complémentaires sont renvoyées à la ligne. Le technicien dispose aussi d’un bouton d’aperçu PDF réel, généré par le même moteur que le document imprimé. Le PDF reste le document officiel destiné à l’impression.
- Les factures peuvent être exportées en PDF, Excel et Word. Les rapports de gestion, les rapports RH de présence, les inventaires physiques et les fiches d’achat peuvent être téléchargés en PDF, Excel et Word (Excel RH conserve le classeur de préparation de paie).
- L’application dispose d’un manifeste PWA, d’un service worker et d’icônes d’installation. L’installation distante nécessite un domaine permanent avec HTTPS. Sur iPhone, l’installation se fait via Partager > Ajouter à l’écran d’accueil. Sur Android/PC, utiliser la commande Installer de Chrome/Edge lorsqu’elle apparaît.
- Pour préparer un téléphone au pointage hors connexion : se connecter à ZÉNITH avec Internet, ouvrir « Pointage hors ligne », attendre la fin du chargement puis rouvrir une fois la page si le navigateur vient d’installer le service worker. Installer ensuite ZÉNITH sur l’écran d’accueil. L’application garde la file d’attente sur le téléphone même si elle est fermée.
- Le pointage hors connexion doit être préparé sur chaque appareil pendant qu’il est connecté : ouvrir « Pointage hors ligne » au moins une fois. L’autorisation est valable 7 jours. Les événements saisis sans réseau sont stockés sur l’appareil puis synchronisés au retour du réseau. Ils sont marqués OFFLINE_SYNC et l’heure déclarée par l’appareil doit être contrôlée par RH/Direction.
- Le technicien peut ajouter des points de vente via Paramètres > Points de vente. Les quatre magasins historiques sont préchargés.
- Cette version ne synchronise pas encore les ventes, stocks, caisses et achats hors connexion entre magasins. Elle n’installe pas non plus un serveur local autonome dans chaque magasin. PostgreSQL central et réplication multi-site restent des étapes distinctes avant une exploitation multi-site sans dépendance au serveur central.
- Le nom de domaine n’est pas acheté ni configuré dans cette archive. Les liens Cloudflare temporaires existants ne deviennent pas permanents par la seule installation de la PWA.
