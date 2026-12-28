# VisionForge

[**Ouvrir la démo**](https://ghaaani.github.io/visionforge-ai/) · [English](README.md) · [Code](docs/app.js) · [Test](tests/smoke.py)

Transformez un enregistrement en storyboard imprimable et horodaté. Vérifiez les changements proposés, nommez les images utiles et exportez la liste des plans. Votre vidéo reste sur votre appareil.

![VisionForge — aperçu sur ordinateur](docs/preview.webp)

## Réalisé avec

- **Langages :** HTML, CSS et JavaScript pour l’application web, Python pour les outils facultatifs
- **Dans le navigateur :** modules ES, vidéo HTML, Canvas, Web Animations, Web Audio, presse-papiers et styles d’impression
- **Outils Python :** OpenCV, NumPy, ReportLab et FFmpeg
- **Tests et hébergement :** Playwright et GitHub Pages
- **Compétences :** traitement vidéo, vision par ordinateur classique, dessin de données, mise en page pour l’impression

## Prise en main rapide

1. Attendez le chargement du cours de 16 secondes. Chaque image retenue passe de la vidéo au storyboard. Sélectionnez **Balance** pour aller à la quatrième seconde.
2. Renommez le plan, retirez une image et utilisez **Capture this frame** pour en ajouter une autre. Les images retirées peuvent être rétablies.
3. **Save JSON** enregistre la liste et **Print or PDF** imprime les images. **Copy chapters** copie les temps et les titres pour la description d’une vidéo. Exportez avant d’ouvrir une autre vidéo.
4. Avec **Open video**, ouvrez un enregistrement local, ou déposez le fichier sur la page. Le graphique montre les changements de l’image au fil du temps. Baissez le seuil pour garder les transitions discrètes. Vos titres sont conservés.

## Fonctionnement

Le navigateur compare les échantillons réduits de la vidéo en calculant la moyenne des différences absolues sur les composantes RVB. L’intervalle est le maximum entre 0,5 seconde et la durée divisée par 240. Chaque vignette possède un titre modifiable et un repère temporel. Exemple JSON : `{"seconds":4,"label":"Équilibre"}`.

### Outils Python facultatifs

Utilisez Python 3.10 ou une version ultérieure dans un environnement virtuel. OpenCV sélectionne des images stables et ReportLab produit le PDF. Pour parcourir un dossier, ajoutez `--recursif --uniques`.

```sh
python -m pip install -r requirements.txt
python tools/videos_vers_pdf.py docs/design.webm --sortie results
```

Pour la recherche par modèle, installez FFmpeg avec ffprobe dans le PATH. Sur un ordinateur, sélectionnez une zone de votre propre vidéo puis appuyez sur Entrée. La seconde commande analyse le dossier clips et écrit les rapports.

```sh
python tools/reference.py --make-template clip.mp4 --at 4
python tools/reference.py --input clips --template reference_source.png --output review
```

## Exécution locale

Clonez le dépôt et servez les fichiers statiques avec Python 3. L’application web ne nécessite ni compilation ni clé API.

```sh
git clone https://github.com/Ghaaani/visionforge-ai.git
cd visionforge-ai
python -m http.server 8080 --bind 127.0.0.1 --directory docs
```

Ouvrez [localhost:8080](http://127.0.0.1:8080/). GitHub Pages utilise `main` → `/docs`.

## Vérification

La vidéo fournie doit donner quatre repères à 0, 4, 8 et 12 secondes au seuil par défaut. Le test modifie, exporte, retire et ajoute des images avant de relancer l’analyse. La commande Python doit produire un PDF de quatre pages.

Depuis la racine du dépôt, lancez le test dans un second terminal en laissant le serveur actif.

```sh
python -m pip install playwright
python -m playwright install chromium
python tests/smoke.py
```

## Périmètre et limites

Le détecteur utilise la vision classique, sans modèle entraîné, transcription ni masquage automatique. Des plans très courts peuvent échapper à la détection et les mouvements de caméra créer de faux positifs. Ouvrir une autre vidéo remplace le storyboard. Les codecs dépendent du navigateur. Le sélecteur de zone graphique facultatif reste à tester sur ordinateur.

## Référence de conception

[Descript](https://www.descript.com/video-editing) — une référence pour naviguer entre un plan et la vidéo d’origine. VisionForge utilise des images clés.
