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

Ești și proprietar, deci confirmi convocările, votezi și confirmi documentele la fel ca ceilalți. Pașii aceștia sunt descriși în **Ghidul proprietarului**.

!!! sfat "Ordinea recomandată la început"
    1. Verifici datele asociației. 2. Imporți apartamentele și proprietarii. 3. Treci mandatele conducerii. 4. Trimiți invitațiile. 5. Înregistrezi acordurile date pe hârtie. Apoi poți convoca prima ședință.

{{> comun/cont.md}}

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

{{> comun/cod.md}}

{{> comun/profil.md}}

### Datele tale, ca președinte

Pentru că tu ții evidența, datele tale ți le completezi singur: în **Profil**, la **Datele mele**, apasă **Editează datele mele**. Dacă schimbi e-mailul sau telefonul, acordul pe acel canal se retrage și îl dai din nou, cu un cod.

{{> comun/intrebari.md}}
