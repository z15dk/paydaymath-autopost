# Money Math autopost: opsætning (ca. 30 min, én gang)

Robotten kører gratis på GitHub. Hver dag poster den 1 reel og 2 stories på skiftende tidspunkter
(se POSTPLAN.md). Den tjekker hver halve time, om noget skal ud. Den bruger Instagrams officielle API, så kontoen er sikker.

Mappen indeholder allerede alle 30 reels (med captions, kilder og AI-mærke) og 60 story-billeder.

## 1. Instagram: gør kontoen professionel
I Instagram-appen: Indstillinger > Kontotype og værktøjer > Skift til professionel konto > vælg **Creator**.

## 2. GitHub: læg mappen op
1. Opret en gratis konto på github.com (eller brug din eksisterende).
2. Opret et **offentligt** repository, fx `moneymath-autopost`.
   Det skal være offentligt, fordi Instagram henter videoerne fra en offentlig adresse.
   Der ligger ingen koder i det: dit login gemmes som hemmelige "secrets".
3. Upload hele indholdet af mappen `autopost` (også den skjulte `.github`-mappe).
   *Claude kan oprette repo'et og lægge filerne op for dig, hvis du siger til.*
4. Settings > Pages > Source: **Deploy from a branch** > Branch: `main` / `(root)` > Save.

## 3. Meta: hent en adgangsnøgle (token)
1. Gå til developers.facebook.com, log ind med Facebook og vælg **My Apps > Create App**.
2. Vælg brugsscenariet **Instagram** ("Administrer beskeder og indhold på Instagram") og apptypen **Business**.
3. I appen: **Instagram > API setup with Instagram business login**.
4. Tryk **Add account / Generate token** ud for din Instagram-konto, log ind på Instagram og godkend.
   Beder den om det: under App roles > Roles tilføj kontoen som *Instagram Tester* og godkend
   invitationen i Instagram (Indstillinger > Apps og websites > Tester-invitationer).
5. Kopiér den lange token. Den gælder 60 dage, og robotten fornyer den selv hver mandag.

Appen kan blive i udviklingstilstand. Den skal ikke godkendes af Meta, da den kun poster på din egen konto.

## 4. GitHub: gem nøglerne som secrets
I repo'et: Settings > Secrets and variables > Actions > **New repository secret**:
- `IG_TOKEN` = tokenen fra trin 3.
- `GH_PAT` = en GitHub-nøgle, så robotten kan gemme den fornyede token:
  github.com > Settings > Developer settings > Fine-grained tokens > Generate new token >
  kun dette repository > Permissions: **Secrets: Read and write** > udløb: 1 år.

## 5. Test
Actions > **Daily Instagram post** > Run workflow:
1. `check`: viser dit brugernavn, hvis token virker.
2. `reel-dry-run`: viser hvad der ville blive postet, uden at poste.

Tiderne står i `schedule.json` ("time" og "times") og kan rettes direkte. Teksterne står i `captions-seo.json`.

## 6. Vælg startdato
Ret `start_date` i `config.json` (nu 2026-12-28). Dag 1 postes den dato, dag 2 dagen efter osv.
Når alle 30 reels er postet, stopper reels (de bliver ikke genbrugt). Stories kører i ring.

## Stories
Alle 30 dages stories ligger klar i `media/stories/` (dayNN-1.jpg og dayNN-2.jpg). Robotten poster
billede 1 og et par timer senere billede 2 (svaret) samme dag. Efter dag 30 starter stories forfra.
Vil du hellere poste stories selv med quiz/afstemning: sæt `"post_stories": false` i `config.json`.
Nye stories: læg dem i stories-mappen og kør
`python3 tools/build_schedule.py <reels-mappe> <stories-mappe>`.

## Godt at vide
- Opslag via API kan **ikke** få stickers, links, afstemninger eller musik. Vil du have en
  afstemning i en story, skal den dag postes i hånden.
- Et opslag kommer typisk 0-45 min. efter det planlagte tidspunkt (GitHub kører ikke på sekundet).
- Fejler en postning, får du en mail fra GitHub. Log over alt postet: `state/posted.json`.
- Robotten poster aldrig det samme to gange samme dag, selv hvis den køres igen.
- Tjek renter og tal i captions den uge, de postes (fx dag 3 og 17).
