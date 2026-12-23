titlu: Ghidul președintelui
rol: presedinte
descriere: Cum pui asociația în Asocio, convoci și conduci adunările, publici documentele cu dovada informării și ții registrele, pas cu pas.

## Pe scurt

<p class="intro">Ca președinte, ești cel care pune asociația în Asocio și o ține la zi. Aplicația îți pregătește actele cerute de Legea nr. 196/2018 (afișul, tabelul nominal convocator, procesul-verbal, registrele) și păstrează dovada fiecărui pas.</p>

Ce poți face, pe scurt:

| Zona | Ce faci |
|---|---|
| Asociația | Completezi datele de identificare, scările și apartamentele |
| Apartamente și proprietari | Adaugi sau imporți proprietarii, cu cotele-părți și contactele, și le trimiți invitațiile |
| Acorduri de comunicare | Vezi cine primește convocări pe e-mail sau SMS și înregistrezi acordurile date pe hârtie |
| Conducere și roluri | Treci mandatele: președinte, membri în comitetul executiv, cenzor |
| Ședințe | Creezi, convoci și conduci adunările generale și ședințele comitetului, cu vot și proces-verbal |
| Documente | Publici documente și urmărești cine le-a luat la cunoștință |
| Registre | Ții registrele asociației, inclusiv cartea de imobil, și faci corecturi cu istoric |
| Mesaje trimise | Vezi câte e-mailuri și SMS-uri a trimis Asocio în numele asociației |
| Jurnal de audit | Vezi cine, ce și când a făcut în aplicație |
| Asistent (opțional) | Discuți cu el de pe orice pagină: îți recomandă ce urmează și îți pregătește ciornele; tu verifici, hotărăști și salvezi |

Ești și proprietar, deci confirmi convocările, votezi și confirmi documentele la fel ca ceilalți. Pașii aceștia sunt descriși în **Ghidul proprietarului**.

!!! sfat "Ordinea recomandată la început"
    1. Verifici datele asociației. 2. Imporți apartamentele și proprietarii. 3. Treci mandatele conducerii. 4. Trimiți invitațiile. 5. Înregistrezi acordurile date pe hârtie. Apoi poți convoca prima ședință.

{{> comun/cont.md}}

## Acordul de prelucrare a datelor

Dacă aplicația e găzduită de Asocio, la prima intrare vezi **Acordul de prelucrare a datelor**. Asociația hotărăște ce date introduce, iar Asocio le păstrează în numele ei; legea cere un acord scris pentru asta.

1. Citește acordul. La sfârșit vezi datele asociației care apar în el; dacă lipsesc, apasă **Editează datele** și completează-le.
2. Bifează că îl accepți în numele asociației și apasă **Accept acordul**.

Până îl accepți, celelalte pagini ale aplicației nu se deschid pentru tine; proprietarii nu sunt afectați. Aplicația păstrează textul acceptat, numele tău, data și ora. Găsești acordul oricând în **Asociația**, de unde îl poți și tipări.

Când apare o versiune nouă, vezi un anunț în partea de sus a paginilor. Poți lucra mai departe: până o accepți, rămâne valabilă cea veche.

## Tabloul de bord

**Tabloul de bord** îți arată starea asociației dintr-o privire:

- **Apartamente**, **proprietari înrolați** (cu cont activ), **acorduri pentru e-mail și SMS** și câți proprietari sunt **fără niciun acord** (aceștia sunt convocați doar prin afiș și tabel);
- **Mesaje trimise** în luna curentă;
- **Necesită atenția ta**: apartamente fără proprietar, proprietari fără contact, neinvitați, invitații expirate. Butonul **Vezi** te duce direct la lista filtrată;
- **Activitate recentă**, din jurnalul de audit;
- **Următoarea ședință** și **conducerea asociației**.

![Tabloul de bord al președintelui](img/presedinte-tablou.jpg)

## Asociația, apartamentele și proprietarii

### Datele asociației

În **Asociația** vezi denumirea, codul fiscal, înregistrarea, adresa, contactul, scările și suma cotelor-părți. Apasă **Editează datele** ca să le completezi sau să le corectezi. Tot aici alegi **limba implicită** a asociației, folosită pentru invitații și pentru proprietarii care nu și-au ales limba.

![Datele asociației](img/presedinte-asociatie.jpg)

### Importul apartamentelor și al proprietarilor

Cel mai repede pui blocul în aplicație dintr-un fișier CSV:

1. În **Apartamente și proprietari**, apasă **Importă CSV** și apoi **Descarcă modelul**.
2. Completează modelul în Excel: un rând pentru fiecare proprietar. Pentru coproprietari, repetă apartamentul pe rânduri separate.
3. Salvează cu **Salvare ca → CSV UTF-8** și încarcă fișierul.

| Coloana | Ce scrii |
|---|---|
| `scara` | A, B, 1… (gol dacă blocul are o singură scară) |
| `apartament` | numărul apartamentului (singura coloană obligatorie) |
| `etaj`, `camere` | opționale |
| `suprafata` | suprafața utilă în m², de exemplu 52,30 |
| `cota_parte` | cota-parte indiviză în procente, de exemplu 1,5625 |
| `prenume`, `nume` | proprietarul |
| `email`, `telefon` | contactul pentru invitația de înrolare |
| `calitate` | proprietar sau coproprietar |

Importul se poate repeta: apartamentele și persoanele existente (recunoscute după e-mail sau telefon) nu se dublează. Separatorul poate fi „;” sau „,”.

![Importul din CSV](img/presedinte-import.jpg)

Ai lista doar pe hârtie? Dacă pornești **asistentul**, o poți fotografia și îți pregătește el rândurile pentru import. Vezi capitolul **Asistentul**.

### Lista apartamentelor

Lista arată, pentru fiecare apartament, proprietarii, cota-parte, starea contului (**Înrolat**, **Invitat**, **Invitație expirată**, **Neinvitat**, **Fără contact**) și acordurile de comunicare. Sus vezi și **suma cotelor**, care ar trebui să dea 100%. Poți căuta după nume sau număr și filtra după scară și stare.

Poți adăuga oricând un apartament cu **Apartament nou** sau un proprietar dintr-un apartament existent. Când un apartament se vinde, **închei proprietatea** vechiului proprietar și îl adaugi pe cel nou: istoricul rămâne.

![Apartamente și proprietari](img/presedinte-apartamente.jpg)

### Invitațiile de înrolare

Proprietarii primesc contul doar prin invitație. Invitația pleacă pe **e-mail** sau, dacă lipsește, pe **SMS**.

- **Una câte una:** deschide persoana și apasă **Trimite pe e-mail** sau **Trimite pe SMS**.
- **În grup:** în lista apartamentelor, bifează persoanele și apasă **Invită selectații**, sau apasă **Invită toți neînrolații**.

Linkul e valabil **14 zile** și o singură dată. O retrimitere anulează linkul vechi. Invitațiile expirate apar pe tabloul de bord, ca să le retrimiți.

Pe pagina unei persoane vezi și editezi contactul, starea contului, mesajele trimise, acordurile de comunicare și jurnalul acțiunilor ei.

![Pagina unui proprietar](img/presedinte-persoana.jpg)

### Când un proprietar și-a uitat parola

Proprietarii își resetează singuri parola, din pagina de autentificare (**Ai uitat parola?**). Dacă nu reușesc, deschide persoana din **Apartamente și proprietari** și, la **Cont Asocio**, deschide **A uitat parola?**. Apasă **Trimite link pe e-mail** sau **Trimite link pe SMS**: linkul pleacă pe contactul cu care intră în cont și e valabil 24 de ore. Mesajul apare în **Mesaje trimise** ca „Link de resetare a parolei” și se socotește ca orice alt mesaj.

Pentru un cont care nu a fost încă activat nu există resetare: retrimite **invitația de înrolare**.

![Resetarea parolei din pagina proprietarului](img/presedinte-resetare-parola.jpg)

## Acordurile de comunicare electronică

Convocările și hotărârile pleacă pe e-mail sau SMS **doar** către cei care și-au dat acordul scris pentru acel canal. Ceilalți sunt convocați prin afiș la avizier și tabel nominal convocator.

În **Acorduri de comunicare** vezi, pentru fiecare proprietar, starea acordului pe e-mail și pe SMS, cu data și modul în care a fost dat. Butonul **Textul acordului** arată textul exact pe care îl semnează proprietarii.

Proprietarii își dau acordul singuri, din Profil, cu un cod de confirmare. Pentru cei care semnează pe hârtie:

1. Tipărește textul acordului și cere-l semnat.
2. Deschide persoana și apasă **Înregistrează un acord semnat pe hârtie**.
3. Alege canalul, data semnării și încarcă formularul scanat.

Dacă un proprietar își retrage acordul în scris, înregistrează retragerea de pe pagina lui. Acordurile nu se șterg: retragerile rămân în istoric.

![Acordurile de comunicare](img/presedinte-acorduri.jpg)

## Conducerea și rolurile

În **Conducere și roluri** treci mandatele: **Președinte**, **Membru în comitetul executiv** și **Cenzor**.

1. La **Mandat nou**, alege rolul și persoana.
2. Completează data de început și, opțional, hotărârea de alegere (de exemplu „Hotărârea AG nr. 3 din 12.03.2025”).
3. Pentru un cenzor din afara asociației (de exemplu un expert contabil), bifează **Cenzor din afara asociației** și completează datele lui.
4. Apasă **Adaugă mandatul**.

Președintele și membrii comitetului se aleg doar dintre proprietari. Un președinte nou încheie automat mandatul celui vechi, la aceeași dată. Mandatele încheiate rămân în istoric, așa că lista conducerii e corectă pentru orice dată din trecut.

Dacă data de început sau hotărârea de alegere e greșită, apasă **Editează mandatul** în dreptul persoanei și corecteaz-o. Merge și pentru mandatul tău, creat automat la înrolare cu data din acea zi. Dacă muți începutul mandatului de președinte, mandatul președintelui dinainte se încheie la noua dată. Jurnalul de audit păstrează cine a făcut corectura, când, și valorile vechi și noi.

![Conducere și roluri](img/presedinte-roluri.jpg)

## Ședințele

Asocio acoperă **adunarea generală** (ordinară sau extraordinară) și **ședința comitetului executiv**. O ședință trece prin stările **Ciornă → Convocată → În desfășurare → Încheiată**, apoi procesul-verbal ajunge în registru.

### 1. Creează ședința

1. În **Ședințe**, apasă **Ședință nouă**.
2. Alege tipul, data și ora, locul, dacă se participă fizic, online sau amândouă, și linkul online.
3. Adaugă, dacă vrei, informații pentru proprietari (de exemplu termenul de confirmare).
4. Alege cum se calculează **cvorumul**: după numărul de apartamente, după cotele-părți sau după amândouă.
5. Apasă **Salvează**. Ședința e **ciornă**, vizibilă doar conducerii.

![Ședință nouă](img/presedinte-sedinta-noua.jpg)

### 2. Pregătește ordinea de zi

Pe pagina ședinței, la **Ordinea de zi**:

- **Adaugă punct**: titlu, descriere și dacă punctul e **supus votului** (cu tipul de majoritate) sau doar **informare, fără vot**;
- **Atașează document** la un punct (oferte, rapoarte, proiecte) sau la toată ședința;
- schimbă ordinea cu săgețile ↑ ↓ sau **Scoate** un punct.

Propunerile trimise de proprietari apar sub ordinea de zi. Le poți **prelua pe ordinea de zi** sau marca **Nu o preiau acum**.

![Ordinea de zi a unei adunări convocate](img/presedinte-ordine.jpg)

### 3. Convoacă

Apasă **Convoacă**. Pagina îți arată ce se întâmplă și ce mai e de verificat:

1. Lista celor convocați se fixează și devine **tabelul nominal convocator**, pe care îl tipărești pentru semnături.
2. La adunarea generală, tipărești **afișul**, îl pui la avizier și consemnezi data, cu o fotografie.
3. Convocarea pleacă pe **e-mail și/sau SMS** doar către cei cu acord scris pe acel canal.
4. Ordinea de zi și documentele devin vizibile celor convocați, care își pot confirma participarea.

Aplicația verifică termenul de convocare configurat și te avertizează dacă lipsește ceva (ordinea de zi, locul, data).

![Pasul de convocare](img/presedinte-convoaca.jpg)

!!! atentie "Baza legală rămâne afișul și tabelul"
    Până la o eventuală modificare a Legii nr. 196/2018, convocarea legală este **afișul la avizier** împreună cu **tabelul nominal convocator**. E-mailul, SMS-ul și confirmarea din aplicație sunt dovezi în plus, nu le înlocuiesc.

### 4. Urmărește convocarea

Tabul **Convocare** al ședinței adună dovezile:

- **Afiș la avizier**: **Tipărește afișul**, apoi **Consemnează afișarea** cu data și o fotografie;
- **Tabel nominal convocator**: **Tipărește tabelul**, apoi bifează **Marchează semnat** pe fiecare rând sau încarcă tabelul semnat scanat;
- **Cine a luat la cunoștință**: câți au apăsat „Am luat la cunoștință” și pentru cine nu există încă nicio dovadă;
- **Trimite reamintire celor care n-au confirmat**, pe e-mail și SMS, doar unde au acord. Următoarea reamintire se poate trimite după 20 de ore.

Dacă adaugi proprietari după convocare, butonul **Trimite pe e-mail / SMS celor noi** îi adaugă în tabel și le trimite convocarea.

![Dovezile convocării, pe fiecare proprietar](img/presedinte-convocare.jpg)

În tabul **Participanți** vezi răspunsurile (fizic, online, prin reprezentant, nu participă, fără răspuns) și poți **înregistra răspunsul** celor care ți-l spun direct. În coloana din dreapta, **cvorumul estimat** se calculează din aceste răspunsuri.

### 5. Ține ședința: check-in și cvorum

În ziua ședinței apasă **Deschide check-in**. Ședința trece **În desfășurare**.

- În tabul **Prezență**, bifează pentru fiecare participant **Fizic**, **Online** sau **Prin reprezentant** (cu numele reprezentantului).
- **Cvorumul în timp real** se actualizează la fiecare bifă, după apartamente și cote-părți, și îți spune dacă pragul configurat este atins.
- La **Notițele secretarului, pe puncte** scrii pe scurt discuțiile; ele intră în proiectul de proces-verbal.

![Check-in și cvorum în timp real](img/presedinte-checkin.jpg)

#### Lista de prezență semnată pe ecran

Cei prezenți fizic sau online pot semna **lista de prezență** direct în aplicație, cu semnătura lor olografă:

- **Pe dispozitivul conducerii**: în coloana **Semnătura**, apasă **Semnează** în dreptul persoanei și dă-i tableta sau telefonul. Semnează în chenar cu degetul, primește codul pe telefonul sau e-mailul său și îl scrie.
- **Pe telefonul propriu**: proprietarul bifat ca prezent vede pe pagina ședinței butonul **Semnează lista de prezență**.

După semnare, prezența acelei persoane nu se mai poate schimba. Semnăturile apar tipărite în **Anexa: lista de prezență** a procesului-verbal. Reprezentanții și cei fără telefon sau e-mail în evidență semnează în continuare pe hârtie.

![Semnarea listei de prezență pe dispozitivul conducerii](img/presedinte-prezenta-semnatura.jpg)

### 6. Votul pe puncte

În tabul **Vot**, apasă **Deschide votul** când ajungeți la un punct și închide-l după ce au votat toți.

- Cei prezenți votează din aplicație, cu **cod de unică folosință** pe telefon sau e-mail.
- Pe **Pagina votului**, secretarul **consemnează votul** celor care votează în sală sau prin reprezentant. Un vot dat din aplicație, cu cod, nu poate fi schimbat de conducere.
- Rezultatul parțial se vede în timp real, pe apartamente și pe cote-părți, cu filtrele **Prezenți fără vot** și **Au votat**.
- La **Închide votul**, rezultatul se **îngheață**, primește o amprentă și intră în procesul-verbal.

![Votul pe puncte](img/presedinte-vot-tab.jpg)

![Pagina votului: rezultat parțial și voturi pe apartamente](img/presedinte-vot-punct.jpg)

!!! nota "Calcule orientative"
    Cvorumul și majoritățile se calculează după regulile configurate pentru asociație. Regulile de convocare, cvorum și majoritate se verifică cu juristul asociației (Legea nr. 196/2018 și statutul). Votul în scris al absenților e oprit până la verificarea juridică.

### 7. Încheie ședința și procesul-verbal

Apasă **Încheie ședința**. Asocio generează **proiectul de proces-verbal** din datele ședinței: convocarea, prezența și cvorumul, ordinea de zi, rezultatele voturilor.

1. În tabul **Proces-verbal**, apasă **Editează textul** și completează discuțiile.
2. La **Hotărâri** (adunarea generală) sau **Decizii** (comitetul), apasă **Adaugă** pentru fiecare hotărâre, cu textul și votul consemnat.
3. Membrii comitetului pot lucra la proiect, iar cenzorul își poate adăuga **observațiile**.
4. Bifează **Am verificat textul și hotărârile cu secretarul ședinței** și apasă **Publică și înregistrează în registru**.
5. Semnează procesul-verbal: fie în aplicație, cu **Semnează procesul-verbal** (semnătură pe ecran plus cod), fie tipărindu-l (**Tipărește / PDF**), semnându-l pe hârtie și apăsând **Încarcă exemplarul semnat**.

#### Semnăturile procesului-verbal

După publicare, fiecare membru al conducerii (președintele, membrii comitetului executiv, cenzorul) poate semna procesul-verbal în aplicație: deschide tabul **Proces-verbal**, apasă **Semnează procesul-verbal**, citește textul, semnează în chenar și confirmă cu codul primit. Semnătura se leagă de amprenta textului publicat, a hotărârilor și a observațiilor cenzorului. Lista **Semnăturile procesului-verbal** arată cine a semnat, când și în ce calitate; dacă textul ar fi modificat în baza de date, semnătura apare ca nepotrivită. Pe exemplarul tipărit apare secțiunea **Semnături**, cu imaginile și codurile dovezilor.

![Semnăturile procesului-verbal](img/presedinte-pv-semnaturi.jpg)

După publicare, procesul-verbal primește număr în **registrul unic de procese-verbale**, hotărârile primesc numere, iar textul nu se mai poate modifica. O greșeală se corectează doar printr-o **mențiune de corectură** în registru.

![Proiectul de proces-verbal, cu deciziile](img/presedinte-pv.jpg)

### Ședința comitetului executiv

Pașii sunt aceiași, cu două diferențe: sunt convocați doar membrii conducerii, fără afiș la avizier, iar cvorumul se socotește din membrii comitetului cu drept de vot. Procesul-verbal intră tot în registrul unic și îl văd doar membrii conducerii.

## Documentele

În **Documente** publici statutul, regulamentul condominiului, hotărârile, contractele, rapoartele cenzorului, bugetele supuse aprobării și anunțurile importante.

![Lista documentelor](img/presedinte-documente.jpg)

### Creează și publică un document

1. Apasă **Document nou**. Completează titlul, categoria, cine l-a emis (președintele, comitetul, adunarea generală sau cenzorul) și **pentru cine** e: toți proprietarii sau doar conducerea.
2. Scrie un rezumat pentru proprietari și, dacă vrei confirmarea lor, bifează **Cere „Am luat la cunoștință”**, cu un termen. Dacă ai nevoie și de semnătura fiecăruia (de exemplu un acord pentru lucrări), bifează în plus **Cere și semnătura olografă**: proprietarul semnează cu degetul sau cu creionul pe ecran, apoi confirmă cu codul primit.
3. Leagă-l, opțional, de o ședință și de un punct de pe ordinea de zi.
4. Pune textul direct în pagină (ușor de citit pe telefon), un fișier PDF sau imagine de cel mult 10 MB, sau amândouă. Apasă **Salvează ciorna**.
5. Din ciornă, apasă **Publică**. Vezi câte persoane vor fi informate și câte primesc mesaj; bifează trimiterea pe e-mail/SMS și apasă **Publică**.

![Document nou](img/presedinte-document-nou.jpg)

![Publicarea unui document](img/presedinte-publica.jpg)

!!! nota "Documentul publicat nu se mai modifică"
    La publicare, versiunea primește o amprentă SHA-256, iar confirmările se leagă de ea. Pentru o schimbare, apasă **Versiune nouă**: se publică imediat și cere o confirmare nouă de la toți, iar confirmările vechi rămân în istoric. Un document care nu mai e valabil se **retrage**, cu motiv; nu se șterge.

### Urmărește dovada informării

Pe pagina documentului vezi, pentru fiecare proprietar, canalul și **nivelul de dovadă**: Trimis, Livrat, Deschis, Luat la cunoștință (verificat cu cod) sau Pe hârtie. Filtrele **Nedeschis**, **Deschis, fără confirmare** și **Confirmat** te ajută să vezi cine mai trebuie informat.

- **Trimite reamintire** celor care n-au confirmat (pe canalele cu acord).
- Pentru cei fără cont, apasă **Generează borderou pe hârtie**, tipărește-l, adună semnăturile și apasă **Semnat pe hârtie** pe fiecare rând, sau încarcă borderoul semnat.
- **Dovada** de lângă fiecare confirmare arată detaliile verificării: când, pe ce canal, cu ce cod și, la documentele care cer semnătură, **semnătura olografă** a proprietarului.

![Dovada informării pe fiecare proprietar](img/presedinte-dovada.jpg)

!!! nota "Semnătura olografă din aplicație"
    La documentele cu semnătură, nivelul de dovadă devine **Semnat**. Pe pagina **Dovada** vezi imaginea semnăturii și verificarea ei: amprenta imaginii face parte din ce s-a confirmat cu codul, deci o semnătură înlocuită ulterior se vede imediat. Pe **borderoul pe hârtie**, semnăturile date în aplicație apar tipărite în coloana **Semnătura**, alături de cele de pe hârtie. Juridic, e o semnătură electronică simplă (eIDAS), nu una calificată; pentru acte care cer semnătură calificată sau olografă pe hârtie, folosește în continuare borderoul.

![Dovada unei semnături olografe](img/presedinte-dovada-semnatura.jpg)

## Registrele

În **Registre** sunt registrele asociației, cu denumirile din Legea nr. 196/2018. Numerotarea e continuă și nimic nu se șterge: o corectură păstrează versiunea veche în istoric.

| Registru | Ce faci tu |
|---|---|
| Registrul unic de procese-verbale | Se completează singur la publicarea unui proces-verbal; adaugi **mențiuni de corectură** |
| Hotărâri AG și decizii | Index generat din registrul unic; schimbi **starea** unei hotărâri (în vigoare, modificată, abrogată, contestată) |
| Cartea tehnică a construcției | Completezi datele clădirii, documentele pe capitolele A–D și jurnalul evenimentelor (constatări, intervenții, lucrări, revizii, expertize) |
| Cartea de imobil | Înscrii locatarii, pe fiecare apartament |
| Evidența proprietarilor, a mandatelor, a împuternicirilor | Se completează singure din apartamente, roluri și ședințe |
| Evidența corespondenței | Înregistrezi intrările și ieșirile, cu numărul și fișierul |

Butonul **Exportă PDF pentru arhivă** tipărește un registru în format de arhivă.

![Registrele asociației](img/presedinte-registre.jpg)

!!! sfat "Lanțul de verificare"
    Toate înscrierile și corecturile formează un lanț de operații legate criptografic. Sub fiecare registru vezi **amprenta ultimei operații**. Dacă cineva ar modifica ceva pe ascuns, direct în baza de date, lanțul s-ar rupe și verificarea l-ar semnala.

### Cartea de imobil

Cartea de imobil o ții doar tu, ca președinte: o pagină pentru fiecare apartament, în formatul tipizat.

1. Alege apartamentul și apasă **+ Înscrie o persoană**: numele, actul de identitate (tip, serie, număr), data mutării, felul adresei (domiciliu sau reședință) și domiciliul din act.
2. Când cineva se mută, apasă **Plecare** și completează data. Persoana rămâne înscrisă, cu data plecării.
3. Pentru o greșeală, apasă **Corectează**: valoarea veche rămâne în istoric.
4. **Tipărește pagina** sau **Toate paginile** în formatul tipizat.

Seria și numărul actului sunt ascunse implicit; le vezi cu **Arată datele din actul de identitate**. Fiecare afișare și fiecare export se înregistrează în jurnal. Proprietarul fiecărui apartament își vede doar pagina lui; comitetul și cenzorul nu au acces.

![Cartea de imobil](img/presedinte-carte-imobil.jpg)

## Mesajele trimise

În **Mesaje trimise** vezi câte e-mailuri și SMS-uri a trimis Asocio în numele asociației, pe luni: totalul de e-mailuri, de SMS-uri, de **segmente SMS** (unitatea pe care o taxează furnizorul de SMS) și mesajele eșuate.

Tabelele arată mesajele **pe tip** (convocări, notificări de document nou, invitații, coduri de vot și de confirmare) și **pe luni**. Mai jos găsești lista fiecărui mesaj din lună, cu filtre pe canal și tip, și butonul **Descarcă CSV**. Costul comunicărilor se calculează din aceste totaluri.

![Mesajele trimise, pe luni](img/presedinte-mesaje.jpg)

## Jurnalul de audit

**Jurnalul de audit** arată cine, ce și când a făcut în aplicație: convocări, voturi (inclusiv cele consemnate de conducere), confirmări, schimbări de date, afișări ale cărții de imobil. Înregistrările nu se pot modifica sau șterge. Jurnalul îl văd și membrii comitetului și cenzorul.

![Jurnalul de audit](img/presedinte-jurnal.jpg)

## Asistentul

<p class="intro">Asistentul e o fereastră de discuție, pe orice pagină din aplicație. Îi scrii ca unui secretar sau îi arăți o poză, iar el caută în aplicație, îți spune ce ar urma și îți pregătește ciornele. De hotărât hotărăști tu: nimic nu intră în evidență până nu verifici și nu salvezi.</p>

Asistentul e **opțional** și la început e **oprit**. Îl vezi doar tu, ca președinte. Folosește Claude, un model de inteligență artificială al companiei Anthropic. Legătura cu furnizorul o ține Asocio, deci nu ai nimic de configurat.

### Cu ce te ajută

| Îi ceri | Exemplu | Ce primești |
|---|---|---|
| **Ce urmează** | „Ce am de făcut?” | Recomandări, fiecare cu motivul ei și cu pagina de unde a aflat |
| **Ședință nouă** | „Ședință de comitet marți, 12 ianuarie, la 19:00, despre lift și deszăpezire.” | Ședința cu data, locul și ordinea de zi, ca ciornă. De convocat o convoci tu |
| **Proces-verbal** | Poza ciornei de la ședință sau câteva notițe | Discuțiile, așezate pe punctele ordinii de zi, și hotărârile propuse, pentru proiectul de proces-verbal |
| **Hotărâre sau decizie** | „Se prelungește contractul de curățenie până la 31 decembrie 2027, 4 pentru, 0 împotrivă.” | Textul deciziei luate la o ședință încheiată, cu votul consemnat |
| **Anunț sau document** | „Joi, între 9 și 13, se oprește apa caldă pe scara B.” | Documentul scris, ca ciornă. De publicat îl publici tu |
| **Consultare** | „Întreabă proprietarii dacă vor camere video la intrare.” | Întrebările și variantele de răspuns, ca ciornă |
| **Actualizare date** | „Apartamentul 15 are 52,30 m².” | Valoarea veche și cea nouă, una lângă alta; bifezi ce accepți |
| **Import proprietari** | Poza listei de pe hârtie, tipărită sau scrisă de mână | Rândurile citite, de verificat înainte de import |
| **Corespondență** | Poza unei adrese primite | Înregistrarea pentru evidența corespondenței |
| **Eveniment în cartea tehnică** | „Pe 20 decembrie s-a spart o țeavă în subsol.” | Înscrierea pentru jurnalul evenimentelor |

Poți și să îl întrebi cum se face ceva în aplicație, de exemplu „Cum trimit convocarea celor care nu vor e-mail?”. Îți răspunde pe scurt și îți arată pagina potrivită.

### Pornește asistentul

1. În **Asociația** sau în **Profil**, la **Asistent**, apasă **Vezi cum îl pornești**.
2. Citește ce date pleacă și bifează cele două acorduri: despre date și despre cost.
3. Apasă **Pornește asistentul**. În dreapta jos, pe orice pagină, apare butonul **Asistent**.

Asociația plătește cât consumă asistentul, la costul furnizorului, pe lângă abonament. La **Folosire luna aceasta** vezi cât s-a consumat și care e limita. Când o cerere ar trece de limită, asistentul nu o mai trimite până luna viitoare. Limita o stabilește Asocio; dacă vrei alta, scrie-ne.

Îl oprești oricând cu **Oprește**, din **Setări asistent**. După schimbarea președintelui, noul președinte îl pornește din nou.

![Setările asistentului](img/presedinte-asistent-setari.jpg)

!!! nota "Dacă aplicația rulează pe serverul vostru"
    Fără serviciul Asocio, la **Setările asistentului** adaugi o cheie API din contul asociației la Anthropic, alegi modelul și pui limita lunară. Consumul îl plătiți direct la Anthropic.

### Discută cu el

1. Apasă **Asistent**, în dreapta jos, și scrie ce ai nevoie, cu cuvintele tale. Cu semnul de aparat foto adaugi până la 6 poze.
2. Asistentul caută ce îi trebuie, te întreabă ce nu e clar și îți răspunde. Durează de la câteva secunde până la un minut sau două. Poți închide fereastra și continua altceva; răspunsul te așteaptă acolo.
3. La o recomandare apeși **Alege** dacă o vrei. Poți alege mai multe, apoi trimiți.
4. Când a pregătit ceva, ciorna apare în discuție. O schimbi tot de acolo, de exemplu „mută la ora 20” sau „adaugă și reparația acoperișului”.
5. Apeși **Verifică și salvează**, te uiți peste ea și o salvezi tu.

Pentru alt subiect, apasă **Discuție nouă**: răspunde mai bine și costă mai puțin. Ciornele rămân la **Ciorne care te așteaptă**, în pagina **Asistent**.

Dacă știi deja ce vrei, apasă **Cu asistentul** în **Ședințe**, **Documente**, **Consultări**, **Registre** ori în tabul **Proces-verbal** al unei ședințe.

![Discuția cu asistentul: recomandări și o ciornă de ședință](img/presedinte-asistent.jpg)

!!! sfat "Ca să citească bine o poză"
    Fotografiază foaia de sus, cu lumină bună, întreagă în cadru. Pentru mai multe pagini, fă câte o poză pentru fiecare. Acoperă ce nu e nevoie să trimiți, de exemplu CNP-ul.

### Verifică și salvează

În stânga vezi ce ai scris și pozele tale, în dreapta ciorna. Corectezi direct în câmpuri.

- **Nu era scris, completează tu** arată ce lipsește. Asistentul are regula să nu inventeze o dată sau o sumă.
- **Asistentul te întreabă** arată ce n-a fost clar din cererea ta.
- La procese-verbale, decizii, date și liste, ce n-a putut citi sigur e marcat ca **neclar**, cu variantele posibile. Nu poți salva până nu alegi sau corectezi.

Citește tot, nu doar ce e marcat, și verifică și recomandările: asistentul poate greși și acolo unde pare sigur. Apoi apasă butonul de salvare, de exemplu **Salvează ședința ca ciornă**. Ședințele, documentele și consultările rămân ciorne, ca și cum le-ai fi completat tu. Corespondența și evenimentele primesc număr la salvare și nu se mai șterg, doar se corectează.

**Salvează ciorna** o păstrează ca să continui mai târziu. **Renunță la ciornă** o șterge, cu tot cu poze.

![O ședință pregătită dintr-o frază](img/presedinte-asistent-sedinta.jpg)

#### Procesul-verbal, din ciorna de la ședință

Întâi închei ședința în aplicație. Apoi, în tabul **Proces-verbal**, apasă **Cu asistentul** și trimite poza notițelor sau textul lor.

Convocarea, prezența, cvorumul și voturile numărate în aplicație le pune Asocio, din datele ședinței. Asistentul nu le poate schimba. El așază discuțiile pe puncte și propune hotărârile. Pentru fiecare, lași sau scoți bifa **Trece ca hotărâre** (sau **Trece ca decizie**) și verifici votul. Dacă votul lipsește din notițe, îl scrii tu cum a fost consemnat. O propunere respinsă la votul din aplicație nu poate fi trecută ca hotărâre.

La **Pune în proiectul procesului-verbal**, textul intră în proiect. Îl mai poți edita, iar de publicat îl publici tu, ca de obicei.

![Procesul-verbal pregătit din notițe](img/presedinte-asistent-pv.jpg)

#### Actualizarea datelor

Asocio găsește apartamentul sau persoana și îți arată valoarea de acum lângă cea nouă. Se salvează doar schimbările cu **Accept schimbarea** bifat. Dacă se potrivesc mai multe persoane, alegi tu din listă.

Dacă schimbi un e-mail sau un telefon, acordul de comunicare pe acel canal se retrage și trebuie dat din nou. Contactul cuiva care are deja cont nu se schimbă prin asistent, ci doar de pe pagina persoanei.

![Date actualizate: valoarea veche și cea nouă](img/presedinte-asistent-date.jpg)

#### Importul proprietarilor din poză

Compară fiecare rând cu hârtia. Unde un nume sau un număr e neclar, alege varianta corectă sau bifează **Am comparat cu hârtia, e corect în câmp**. Debifează **Importă rândul** pentru cine nu trebuie adăugat. Importul nu schimbă persoanele care există deja și nu trimite invitații: pe acelea le trimiți tu, după.

![Lista citită din poză, cu ce e de verificat](img/presedinte-asistent-lista.jpg)

### Ce nu face niciodată

- Nu hotărăște și nu salvează nimic fără tine.
- Nu convoacă ședințe, nu trimite mesaje și nu publică.
- Nu votează, nu semnează și nu șterge din evidență.
- Nu schimbă roluri, mandate sau contactul cuiva care are cont.
- Nu vede cartea de imobil.

Nici sfaturi juridice nu dă. Pentru ele, întreabă juristul asociației.

### Ce date pleacă din aplicație

!!! atentie "Datele ajung la furnizorul modelului"
    Când discuți cu asistentul, mesajele tale și pozele ajung la Anthropic, împreună cu numele și datele care apar în ele. Furnizorul le prelucrează și în afara Uniunii Europene și nu își antrenează modelele cu ele. Le șterge în cel mult 30 de zile, în afară de cazurile în care legea îi cere altfel sau sistemele lui semnalează o încălcare a regulilor de utilizare. Conținutul semnalat poate fi păstrat până la 2 ani. Informează proprietarii înainte să folosești asistentul cu datele lor.

- Pleacă și ce caută asistentul în aplicație pentru răspuns: ședințe, ordinea de zi, notițele secretarului, decizii, titluri de documente, numere și termene.
- Numele, telefoanele și e-mailurile proprietarilor pleacă doar când cererea e despre ei.
- **Nu pleacă** lista de prezență, votul fiecăruia, codurile, parolele și cartea de imobil.
- Pozele pleacă fără locul în care au fost făcute.
- Cererile trec prin contul Asocio de la furnizor. Serviciul Asocio care le transmite numără doar consumul și nu păstrează conținutul.
- În Asocio, pozele se șterg după cel mult 7 zile, iar discuțiile și ciornele nefolosite după 30 de zile.
- Fiecare cerere, salvare și schimbare de setări apare în **Jurnalul de audit**, fără ce ați discutat.

{{> comun/cod.md}}

{{> comun/profil.md}}

### Datele tale, ca președinte

Pentru că tu ții evidența, datele tale ți le completezi singur: în **Profil**, la **Datele mele**, apasă **Editează datele mele**. Dacă schimbi e-mailul sau telefonul, acordul pe acel canal se retrage și îl dai din nou, cu un cod.

{{> comun/intrebari.md}}
