# Ανέβασμα στο GitHub (Windows)

Κάνε τα βήματα με τη σειρά, στο PowerShell, μέσα στον φάκελο του project.

## 1. Προετοιμασία

1. Τρέξε `git --version`. Αν δεν υπάρχει, τρέξε `winget install Git.Git` και άνοιξε νέο παράθυρο.
2. Στο GitHub, άνοιξε Settings → Emails και ενεργοποίησε το **Keep my email addresses private**. Αντίγραψε τη διεύθυνση που τελειώνει σε `@users.noreply.github.com`.
3. Όρισε όνομα και αυτή τη διεύθυνση, μόνο για αυτό το project:
   ```powershell
   git init -b main
   git config user.name "Το όνομά σου"
   git config user.email "Η-ΔΙΕΥΘΥΝΣΗ@users.noreply.github.com"
   ```

## 2. Έλεγχος ότι δεν ανεβαίνουν κλειδιά

1. Πρόσθεσε τα αρχεία: `git add .`
2. Τρέξε:
   ```powershell
   git ls-files | Select-String "\.env"
   ```
   Πρέπει να δεις **μόνο** το `.env.agent.example` και το `.env.example`.
3. Τρέξε:
   ```powershell
   git grep --cached -lE "sk-ant-[A-Za-z0-9]"
   ```
   Δεν πρέπει να βγάλει τίποτα.

**Αν βγει οτιδήποτε άλλο, σταμάτα και μην κάνεις commit.** Αν κλειδί ανέβει έστω και για λίγο, διάγραψέ το αμέσως από το platform.claude.com. Δεν αρκεί να σβήσεις το αρχείο, γιατί μένει στο ιστορικό.

## 3. Ανέβασμα

1. Κάνε το πρώτο commit: `git commit -m "Home Ops Agent 0.7.1"`
2. Στο github.com πάτησε New repository. Όνομα `home-ops-agent`, επίλεξε **Private**, και μην προσθέσεις README, .gitignore ή license.
3. Σύνδεσε και ανέβασε:
   ```powershell
   git remote add origin https://github.com/ΤΟ-ΟΝΟΜΑ-ΣΟΥ/home-ops-agent.git
   git push -u origin main
   ```
   Θα ανοίξει ο browser για σύνδεση.
4. Άνοιξε την καρτέλα **Actions** και περίμενε να πρασινίσει το `ci`.

## 4. Πριν το κάνεις δημόσιο

1. Διάβασε το README στη σελίδα του repository, όπως θα το δει κάποιος τρίτος.
2. Άνοιξε ένα αρχείο από τον φάκελο `results` και βεβαιώσου ότι έχει μόνο το ψεύτικο σπίτι.
3. Πρόσθεσε άδεια: Add file → Create new file, όνομα `LICENSE`, κουμπί Choose a license template. Η MIT είναι συνηθισμένη για portfolio.
4. Settings → General → Change visibility → Public.
