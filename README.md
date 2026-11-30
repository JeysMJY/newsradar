# Radar Sentimen Berita

Aplikasi web untuk memantau artikel dari RSS media Indonesia, mengelompokkan sentimen artikel dengan model IndoBERT/RoBERTa, dan melihat ringkasan tren secara real time. Aplikasi berjalan lokal menggunakan FastAPI dan SQLite.

## Tampilan aplikasi

![Tangkapan layar dashboard Radar Sentimen Berita](static/dashboard.png)

## Fitur

- Mengambil artikel dari sumber RSS secara manual atau berkala.
- Mengklasifikasikan artikel sebagai positif, netral, atau negatif beserta skor keyakinannya.
- Menampilkan ringkasan sentimen harian, indeks tren, kata pemicu, grafik per jam, dan live feed.
- Membandingkan pemrosesan sekuensial SISD dengan pemrosesan paralel MIMD.
- Menambah preset atau URL RSS sendiri.
- Mengekspor artikel hari ini ke CSV atau Excel.
- Menyimpan artikel dan hasil analisis secara lokal di SQLite.

## Teknologi

- Python 3.10 atau lebih baru
- FastAPI dan Uvicorn
- SQLite
- Hugging Face Transformers dan PyTorch
- Feedparser
- Chart.js untuk grafik di browser

## Persiapan dan instalasi

Pastikan Python dan Git telah terpasang. Buka terminal pada folder proyek.

Jika mengambil proyek dari GitHub, ganti `USERNAME/REPOSITORY` sesuai alamat repositori:

```bash
git clone https://github.com/USERNAME/REPOSITORY.git
cd REPOSITORY
```

### Windows (PowerShell)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Jika PowerShell menolak aktivasi environment, jalankan perintah berikut hanya untuk terminal yang sedang dibuka, lalu aktifkan kembali:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### Linux atau macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

PyTorch dapat berukuran besar. Untuk instalasi CPU pada Windows, proyek menyediakan perintah di `requirements-add.txt`; jalankan perintah di dalam file itu jika instalasi PyTorch dari langkah sebelumnya bermasalah. Untuk akselerasi GPU, pasang build PyTorch yang sesuai dengan perangkat dari [halaman resmi PyTorch](https://pytorch.org/get-started/locally/).

## Menjalankan aplikasi

```bash
python main.py
```

Atau jalankan server ASGI secara langsung:

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

Buka <http://127.0.0.1:8000> di browser. Untuk menghentikan server, tekan `Ctrl+C` di terminal.

Pada analisis pertama, Transformers mengunduh model `w11wo/indonesian-roberta-base-sentiment-classifier` dari Hugging Face. Unduhan ini memerlukan koneksi internet dan ruang disk; analisis berikutnya memakai cache lokal. Aplikasi menggunakan CPU (`device=-1`).

Saat pertama berjalan, aplikasi membuat tabel SQLite dan mengisi tiga sumber RSS awal jika daftar sumber masih kosong. Artikel dan log tersimpan di `news.db` pada folder proyek.

## Cara menggunakan

1. Buka dashboard di <http://127.0.0.1:8000>.
2. Pilih **Ambil sekarang** untuk mengambil dan menganalisis artikel saat itu juga.
3. Aktifkan **Live Monitoring** agar RSS diperiksa berkala. Pilih interval, mode SISD/MIMD, dan jumlah worker sebelum atau selama pemantauan.
4. Tambahkan sumber dari daftar preset atau masukkan nama dan URL feed RSS sendiri. Hapus sumber melalui tombol **Hapus**.
5. Jalankan **Benchmark SISD vs MIMD** setelah database berisi artikel untuk membandingkan waktu analisis.
6. Gunakan tombol **CSV** atau **Excel** untuk mengunduh laporan hari ini.

Indeks sentimen berada pada rentang -100 sampai +100. Nilai positif menunjukkan proporsi artikel positif lebih tinggi daripada negatif; nilai negatif menunjukkan sebaliknya. Skor ini adalah klasifikasi model atas teks berita, bukan verifikasi fakta atau nasihat investasi.

## API

API tersedia pada server yang sama dengan dashboard.

| Metode | Endpoint | Kegunaan |
| --- | --- | --- |
| `GET` | `/api/state` | Status pemantauan, sumber, preset, dan ringkasan |
| `GET` | `/api/articles?limit=60` | Daftar artikel terbaru; batas maksimum 300 |
| `POST` | `/api/control` | Mengubah status live, interval (detik), mode, atau worker |
| `POST` | `/api/poll-now` | Meminta pemeriksaan RSS segera |
| `POST` | `/api/sources` | Menambahkan sumber dengan JSON `{"name":"Nama","url":"https://contoh.id/rss.xml"}` |
| `DELETE` | `/api/sources/{id}` | Menghapus sumber berdasarkan ID |
| `POST` | `/api/benchmark` | Benchmark dengan JSON opsional `{"n":48,"workers":4}` |
| `GET` | `/api/stream` | Server-Sent Events untuk status, artikel, dan ringkasan live |
| `GET` | `/api/export?fmt=csv` | Mengunduh laporan harian CSV |
| `GET` | `/api/export?fmt=xlsx` | Mengunduh laporan harian Excel |

Contoh mengaktifkan monitoring:

```bash
curl -X POST http://127.0.0.1:8000/api/control \
  -H "Content-Type: application/json" \
  -d '{"live":true,"interval":60,"mode":"mimd","workers":2}'
```

Nilai interval dibatasi aplikasi menjadi 10–3600 detik. Jumlah worker juga dibatasi sesuai jumlah CPU yang terdeteksi.

## Struktur proyek

```text
newsradar/
├── main.py                 # Aplikasi FastAPI dan endpoint
├── database/db.py          # Skema dan akses SQLite
├── engine/
│   ├── sentiment_bert.py   # Model klasifikasi sentimen
│   └── parallel_runner.py  # Runner SISD dan MIMD
├── services/
│   ├── rss_poller.py       # Pengambilan RSS dan pemrosesan artikel
│   └── trend_analyzer.py   # Ringkasan dan analisis tren
├── static/index.html       # Dashboard web
├── requirements.txt        # Dependensi Python
└── requirements-add.txt    # Perintah opsional instalasi PyTorch CPU
```

## Data dan privasi

Database lokal `news.db` dibuat otomatis dan berisi URL, judul, ringkasan, sumber, hasil klasifikasi, serta waktu publikasi artikel. Database, file jurnal SQLite, virtual environment, cache Python, cache model, dan file rahasia `.env` diabaikan oleh Git. Jangan commit kredensial atau token. Jika rahasia pernah terlanjur di-commit, menghapusnya dari file saja tidak menghapusnya dari riwayat Git; cabut atau rotasi rahasia tersebut.

## Pemecahan masalah

- **Model gagal diunduh:** periksa koneksi internet dan ruang disk, kemudian jalankan ulang aplikasi.
- **Tidak ada artikel:** periksa URL feed RSS dan koneksi ke situs sumber, lalu tekan **Ambil sekarang**. Tidak semua situs selalu menyediakan RSS yang aktif.
- **Benchmark meminta artikel:** lakukan polling setidaknya sekali dan pastikan artikel berhasil masuk ke database.
- **Kehabisan memori saat MIMD:** turunkan jumlah worker atau pilih mode SISD. Setiap proses worker memuat model sendiri.
- **Port 8000 sudah dipakai:** jalankan `uvicorn main:app --host 127.0.0.1 --port 8001` lalu buka port 8001.

## Pengembangan

Kontribusi melalui pull request dipersilakan. Jelaskan perubahan dan langkah reproduksi pada deskripsi pull request. Pastikan tidak menyertakan database lokal, cache model, file environment, atau kredensial.

## Lisensi

Belum ada file lisensi di repositori ini. Tambahkan file `LICENSE` sebelum menetapkan atau mengiklankan ketentuan penggunaan ulang proyek.
