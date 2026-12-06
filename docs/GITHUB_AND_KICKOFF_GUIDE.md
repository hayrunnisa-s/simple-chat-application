# GitHub Kurulumu, Issue Board ve Kickoff Rehberi (Üye 2)

Bu rehber, **Aşama 1 (Kapı 1)** ve **Aşama 2 (Kapı 2)** için Üye 2'nin GitHub üzerinde ve ekip toplantısında atacağı somut adımları tek tek listeler.

---

## 1. GitHub Repository Açma ve Push Etme

1. GitHub'da **New repository** aç:
   - **Repository name:** `simple-chat-application`
   - **Visibility:** Private (veya ekip kararına göre Public — kişisel token/gizli bilgi kesinlikle yok)
   - **Initialize this repository with:** Hiçbirini işaretleme (`README`, `.gitignore`, `license` yerel repoda zaten hazır!).
2. Aşağıdaki komutları `simple-chat-application` klasöründe çalıştır (`<GITHUB_USERNAME>` kısmını kendi GitHub kullanıcı adınla değiştir):
   ```powershell
   git remote add origin https://github.com/<GITHUB_USERNAME>/simple-chat-application.git
   git branch -M main
   git push -u origin main
   ```

---

## 2. 9 Ekip Üyesine Erişim Verme

1. Repo sayfasında **Settings → Collaborators → Add people** yolunu izle.
2. Kalan 8 ekip arkadaşının GitHub kullanıcı adlarını/e-postalarını ekleyip davet gönder.
3. Herkesin daveti kabul edip repoyu klonlayabildiğini kontrol et.

---

## 3. Branch Protection Kuralları (`main` Koruması)

1. **Settings → Branches → Add branch protection rule** (veya **Rules → Rulesets → New branch ruleset**):
   - **Branch name pattern:** `main`
   - İşaretlenecek kurallar:
     - [x] **Require a pull request before merging**
       - Required approvals: **1** *(Not: `common/*` ve entegrasyon dosyaları için PR'da manuel olarak **en az 2 teknik reviewer** istenecek.)*
     - [x] **Do not allow bypassing the above settings** (isteğe bağlı ama tavsiye edilir)
     - [x] **Block force pushes** (allow force pushes kapalı)
     - [x] **Restrict deletions** (allow deletions kapalı)
2. **Settings → General → Pull Requests** altında ekipçe seçilen tek tip merge stratejisini bırak (öneri: yalnızca **Squash and merge** veya yalnızca **Merge commit**).

---

## 4. Issue Board ve İlk Açılacak Issue Listesi

1. Repo sayfasında **Projects → Link a project → New project → Board** oluştur (`COME413 Phase II Board`).
   - Sütunlar: `Backlog`, `Ready`, `In Progress`, `In Review`, `Done`.
2. Aşağıdaki ilk issue'ları açıp sahiplerini ata:

| Issue # | Başlık | Sorumlu | Bağımlılık | Önerilen Hedef Tarih |
|---|---|---|---|---|
| #1 | `[Gate 1] Environment & repo verification for all 9 members` | Tüm ekip (Takip: Üye 2) | — | 07.12.2026 |
| #2 | `[Gate 2] Review and freeze Protocol Contract & module interfaces` | Üye 2 (Üye 3, 4, 5, 6 onaylı) | #1 | 08.12.2026 |
| #3 | `[Module] Implement common/protocol.py, validation.py & unit tests` | Üye 2 | #2 | 10.12.2026 |
| #4 | `[Module] Implement TCP server, accept loop & client registry` | Üye 3 | #2, #3 | 11.12.2026 |
| #5 | `[Module] Implement client networking, receive thread & reconnect` | Üye 4 | #2, #3 | 11.12.2026 |
| #6 | `[Module] Implement Tkinter desktop GUI & queue updates` | Üye 5 | #2 | 11.12.2026 |
| #7 | `[Module] Implement broadcast/unicast message router & unit tests` | Üye 6 | #2, #3 | 11.12.2026 |
| #8 | `[Gate 4] End-to-end integration across protocol, server, client, GUI, router` | Üye 6 (coord) + Üye 2–5 | #3–#7 | 12.12.2026 |
| #9 | `[Test] Functional test matrix & automated test scripts (4.2)` | Üye 7 | #8 | 14.12.2026 |
| #10 | `[Test] Reliability, fault injection & verification (4.3)` | Üye 8 | #8 | 14.12.2026 |
| #11 | `[Test] Performance benchmarks (latency, throughput, delivery) (4.4)` | Üye 9 | #8 | 14.12.2026 |
| #12 | `[Report] Phase II sections (4.1–4.4, Ch. 8, References) & Master DOCX` | İlgili sahipler + Üye 2 (birleştirme) | #9–#11 | 16.12.2026 |
| #13 | `[Media] Voiced PPT (<=10 slides) & OBS MP4 demo (2–3 min)` | Üye 1 (Kontrol: Üye 7 & 8) | #8–#11 | 17.12.2026 |
| #14 | `[Gate 7] Verify and submit group6.zip before 18.12.2026 20:00` | Üye 2 | #12, #13 | 18.12.2026 (<= 18:00) |

---

## 5. Ekibe Gönderilebilecek Hazır Kickoff Mesajı

> Merhaba ekip, Phase II GitHub reposunu açtım ve başlangıç yapısını hazırladım: `<REPO_LINKI>`
>
> **Kapı 1 (07.12.2026 sonuna kadar herkesin yapması gerekenler):**
> 1. GitHub davetini kabul edip repoyu klonlayın.
> 2. `README.md` içindeki komutlarla Python 3 `.venv` oluşturup `python -m unittest discover -s tests -v` komutunu çalıştırın (3 test `OK` vermeli).
> 3. `docs/PROTOCOL_CONTRACT.md` taslağını özellikle **Üye 3, 4, 5 ve 6** inceleyip eksik/eklemek istediğiniz alanları Issue #2 altında yazın.
>
> **Kural hatırlatması:** `main` branch'ine doğrudan push yapmıyoruz; Kapı 1 ve Kapı 2 onaylanmadan paralel kodlamaya başlamıyoruz. Herkes kurulum çıktısını paylaşınca Kapı 1'i kapatıp Kapı 2'yi donduracağız.
