# Efisiensi dan Optimasi Rice Milling Unit (RMU)

Model pendukung keputusan agribisnis Rice Milling Unit (RMU) yang dapat dievaluasi dan divalidasi. Efisiensi tiap RMU diukur dengan Data Envelopment Analysis (DEA), skor efisiensinya dimodelkan dengan gabungan XGBoost dan Elastic Net, faktor yang berpengaruh dijelaskan dengan SHAP, dan kombinasi parameter terbaik dicari dengan Genetic Algorithm (GA). Seluruh hasil ditampilkan pada dashboard Vue 3. Opsi `--model xgboost` mempertahankan rancangan awal yang hanya memakai XGBoost.

Luaran utama:

1. Skor dan peringkat efisiensi setiap RMU.
2. Faktor yang paling berpengaruh terhadap efisiensi.
3. Rekomendasi kombinasi parameter, baik untuk RMU prototipe maupun untuk tiap RMU, beserta ketidakpastiannya.
4. Bukti validitas model: validasi silang bersarang berulang, pembanding model lain, dan uji permutasi.

## Catatan penting tentang data contoh

Berkas `data/data_simulasi_kuesioner_RMU_.xlsx` adalah data simulasi (100 RMU, 144 variabel). Nilainya diacak, sehingga tidak ada hubungan nyata antara fitur dan skor efisiensi. Karena itu model pada data contoh dengan wajar dinilai **Belum valid**: R² validasi silang model gabungan 0,002 dan uji permutasi tidak signifikan (p = 0,118). Tidak ada model yang dapat lebih baik pada data ini karena sinyalnya memang tidak ada. Dashboard menampilkan status tersebut secara eksplisit, menandai SHAP sebagai ilustratif, dan menahan rekomendasi GA kecuali Anda memintanya ditampilkan sebagai ilustrasi. Untuk hasil yang bermakna, ganti dengan data responden sebenarnya (lihat bagian "Menggunakan data kuesioner asli").

## Fitur

Dashboard memiliki enam halaman:

| Halaman | Isi |
|---|---|
| Dashboard | Ringkasan: jumlah RMU, rata-rata skor, sebaran skor, kelas efisiensi, faktor teratas, alur analisis, RMU teratas dan terendah |
| Efisiensi DEA | Tabel peringkat dengan pencarian, filter kelas, dan unduhan CSV; rincian RMU: skor VRS dan CRS, efisiensi skala, jenis skala usaha, RMU patokan, dan perbandingan input atau output |
| Faktor Berpengaruh | Peringkat faktor SHAP (global dan per kelompok), sebaran SHAP per RMU, plot dependensi, penjelasan lokal per RMU |
| Rekomendasi GA | Kombinasi optimal global, rekomendasi per RMU (kenaikan prediksi tiap perubahan beserta galat baku bootstrap), prioritas intervensi lintas RMU, unduhan CSV. Ditahan bila model belum valid |
| Model dan Validasi | Metrik validasi silang bersarang berulang, perbandingan XGBoost, Elastic Net, gabungan, Random Forest, dan rata-rata, saran model, uji permutasi, prediksi lawan aktual, galat, hiperparameter, sensitivitas spesifikasi DEA, pemeriksaan internal pipeline |
| Data dan Variabel | Data RMU hasil pengolahan, peran tiap variabel kuesioner pada model, laporan kualitas data |

## Teknologi

- Dashboard: Vue 3, Vite, Pinia, Vue Router, ApexCharts, Tailwind CSS.
- Pipeline: Python dengan NumPy, pandas, SciPy (program linear HiGHS untuk DEA), scikit-learn, dan XGBoost.
- Dashboard bersifat statis. Pipeline Python menulis `public/data.json`, lalu dashboard membacanya. Tidak ada server yang perlu dijalankan.

## Struktur proyek

```
rmu-efficiency-vue/
├── data/
│   └── data_simulasi_kuesioner_RMU_.xlsx   # data kuesioner (contoh simulasi)
├── scripts/
│   ├── build_data.py                       # titik masuk pipeline (CLI)
│   └── rmu_pipeline/
│       ├── config.py                       # parameter default pipeline
│       ├── raw_columns.py                  # kunci, jenis, dan header setiap kolom kuesioner
│       ├── variables.py                    # peran variabel, definisi faktor, kelompok
│       ├── cleaning.py                     # pembacaan, pembersihan, penyamaan satuan, laporan kualitas
│       ├── features.py                     # faktor menjadi kolom model, pengodean kategori, diagnostik ketergantungan DEA
│       ├── dea.py                          # DEA (CRS, VRS, NIRS, super-efisiensi)
│       ├── model.py                        # XGBoost, Elastic Net, gabungan, validasi silang bersarang, uji permutasi, bootstrap
│       ├── explain.py                      # SHAP tingkat faktor
│       ├── optimize.py                     # Genetic Algorithm
│       └── export.py                       # penyusunan public/data.json
├── public/
│   ├── data.json                           # hasil pipeline (dibaca dashboard)
│   └── favicon.svg
├── src/
│   ├── components/                         # StatCard, DataTable, RmuSelect, ValidityBanner
│   ├── router/                             # enam rute
│   ├── stores/dataStore.js                 # state Pinia dan pemuatan data.json
│   ├── utils/                              # format angka dan konfigurasi grafik
│   ├── views/                              # Dashboard, Efficiency, Factors, Recommendation, Validation, Explorer
│   ├── App.vue
│   └── style.css
├── requirements.txt                        # dependensi Python
├── package.json                            # dependensi dan skrip Node
└── vercel.json
```

## Pemetaan algoritma ke kode

| Langkah algoritma | Modul | Keterangan |
|---|---|---|
| 2. Pengumpulan data | `cleaning.load_table` | Excel atau CSV; pemisah CSV dideteksi dari kecocokan header |
| 3. Pembersihan dan penyamaan satuan | `cleaning.parse_series`, `cleaning.derive` | Angka, Ya/Tidak, bulan, persen; GKP ke ton/tahun; rupiah ke Rp juta; laporan kualitas |
| 4. Pembagian input DEA dan fitur model | `variables.py`, `features.py` | Pemisahan diperiksa otomatis agar tidak ada variabel DEA yang dipakai ulang |
| 5. Pemodelan DEA | `dea.run_dea` | Program linear bentuk envelopment |
| 6. Skor efisiensi sebagai target | `build_data.py` | Skor DEA menjadi target model |
| 7. Peringkat efisiensi | `dea.run_dea` | Seri RMU efisien dipecah dengan super-efisiensi CRS |
| 8. Pemodelan XGBoost | `model.py` | Model gabungan XGBoost dan Elastic Net; validasi silang bersarang berulang, pembanding, uji permutasi, model akhir, model bootstrap |
| 9. Analisis SHAP | `explain.py` | Kontribusi eksak, agregasi per faktor, stabilitas antar lipatan |
| 10. Optimasi GA | `optimize.py` | Per RMU dan kombinasi optimal global |
| 11. Rekomendasi kombinasi parameter | `optimize.py`, `export.py` | Perubahan GA diberi kenaikan prediksi, galat baku bootstrap, SHAP lokal, dan peringkat SHAP global |
| 12. Keluaran | `export.py`, `src/` | `public/data.json` dan dashboard |

## Prasyarat dan instalasi

- Node.js 18 atau lebih baru (diuji pada 22).
- Python 3.9 atau lebih baru (diuji pada 3.12).

Disarankan memakai virtual environment terpisah agar paket Python proyek lain tidak berubah.

```bash
# Python
python -m venv .venv
.venv\Scripts\activate            # Windows (PowerShell atau CMD)
# source .venv/bin/activate       # Linux atau macOS
pip install -r requirements.txt

# Node
npm install
```

Pipeline diuji pada dua kombinasi pustaka: NumPy 1.26.4, pandas 2.1.4, SciPy 1.11.4, scikit-learn 1.3.2, XGBoost 2.0.3 (batas bawah pada `requirements.txt`), dan NumPy 2.5.4, pandas 3.0.6, SciPy 1.18.1, scikit-learn 1.9.1, XGBoost 3.4.1.

## Menjalankan

```bash
npm run build-data        # jalankan pipeline, tulis public/data.json
npm run dev               # dashboard pada http://localhost:5173
npm run build             # build produksi ke dist/
npm run preview           # pratinjau hasil build
```

`npm run build-data` memanggil `python scripts/build_data.py`. Pada Linux atau macOS yang hanya memiliki `python3`, jalankan `python3 scripts/build_data.py` langsung. Pada data contoh (100 RMU) pipeline selesai dalam sekitar dua menit pada satu inti CPU; untuk 300 RMU atau lebih diperkirakan beberapa menit. Mode `--quick` mempersingkat pencarian hiperparameter, pengulangan validasi, uji permutasi, dan GA untuk uji coba.

Opsi CLI:

| Opsi | Bawaan | Fungsi |
|---|---|---|
| `--input` | `data/data_simulasi_kuesioner_RMU_.xlsx` | Berkas Excel atau CSV kuesioner |
| `--sheet` | `Data_100_RMU` | Nama sheet pada berkas Excel |
| `--output` | `public/data.json` | Berkas keluaran untuk dashboard |
| `--ref-year` | `2026` | Tahun acuan untuk umur RMU dan umur mesin |
| `--musim` | `1` | Jumlah musim per tahun untuk mengubah GKP ton/musim menjadi ton/tahun |
| `--labor-source` | `gender_kinship` | Pengelompokan tenaga kerja yang dijumlahkan menjadi input DEA: `gender_kinship`, `payment`, `time`, atau `max` |
| `--labor-features` | `share` | Fitur kualifikasi tenaga kerja: `share` (rasio terhadap total) atau `count` (jumlah orang) |
| `--head-rice` | `percent` | Output beras kepala sebagai persentase atau `volume` (ton) |
| `--rts` | `vrs` | Skala hasil DEA untuk target model: `vrs` (BCC) atau `crs` (CCR) |
| `--orientation` | `input` | Orientasi DEA: `input` atau `output` |
| `--model` | `blend` | Keluarga model: `blend` (XGBoost dan Elastic Net), `xgboost`, atau `enet` |
| `--cv-repeats` | `3` | Jumlah pengulangan validasi silang bersarang |
| `--kappa` | `0.5` | Pengali galat baku bootstrap pada batas bawah kenaikan GA; `0` menonaktifkan |
| `--max-changes` | `5` | Batas jumlah perubahan per RMU pada GA |
| `--permutations` | `50` | Jumlah permutasi uji validitas; `0` untuk melewati |
| `--seed` | `42` | Benih acak; hasil dapat direproduksi pada versi pustaka yang sama |
| `--quick` | mati | Mode cepat untuk uji coba |

Parameter lain (ukuran populasi GA, jumlah model bootstrap, penalti biaya, ambang kelas efisiensi, dan seterusnya) ada di `scripts/rmu_pipeline/config.py`.

## Menggunakan data kuesioner asli

1. Siapkan satu baris per RMU dengan header kolom seperti pada berkas contoh. Teks header yang diharapkan tercantum di `scripts/rmu_pipeline/raw_columns.py`. Urutan kolom tidak berpengaruh; huruf besar, kecil, dan tanda baca tidak dibedakan, dan header yang sangat mirip dipetakan otomatis dengan peringatan pada laporan kualitas.
2. Simpan ke `data/` sebagai `.xlsx` atau `.csv`, lalu jalankan:

   ```bash
   python scripts/build_data.py --input data/data_asli.xlsx --sheet NamaSheet --ref-year 2026
   ```

3. Bila kuesioner mencatat GKP per musim dan RMU menggiling lebih dari satu musim setahun, isi `--musim`. Bila header berbeda dari contoh, ubah teks header pada `raw_columns.py`.
4. Buka halaman **Data dan Variabel**, tab **Kualitas Data**, dan tinjau semua temuan bertanda Ditinjau sebelum mempercayai hasil.
5. Buka halaman **Model dan Validasi**. Bila ada saran model, pertimbangkan menjalankan ulang dengan opsi `--model` yang disarankan.

Perilaku pipeline pada data nyata:

- Kolom wajib (ID, input dan output DEA) yang tidak ditemukan menghentikan pipeline dengan pesan yang menyebut kolom dan kemiripan terdekatnya.
- RMU dengan variabel DEA kosong atau tidak positif dikeluarkan dari DEA dan model, lalu dicantumkan pada laporan kualitas beserta variabelnya.
- Nilai kosong pada fitur dibiarkan kosong; XGBoost menanganinya langsung dan Elastic Net mengisinya dengan median.
- ID RMU yang berulang (misalnya data panel) diberi kunci unik, setiap baris menjadi satu DMU, dan validasi silang mengelompokkan baris dengan ID sama pada lipatan yang sama agar tidak terjadi kebocoran.

## Keputusan metodologis

### DEA

| Input | Sumber | Output | Sumber |
|---|---|---|---|
| GKP (ton/tahun) | Penerimaan GKP | Produksi beras (ton/tahun) | Beras bahan, medium, premium |
| Tenaga kerja (orang) | Jumlah pria dan wanita, dalam dan luar keluarga | Beras kepala | Persentase beras kepala |
| Energi (Rp juta) | Penggunaan energi atau bahan bakar | Penerimaan usaha (Rp juta/tahun) | Total penerimaan usaha |
| Kapasitas mesin (ton beras/jam) | Kapasitas mesin penggilingan | | |
| Aset (Rp juta) | Nilai aset tetap | | |

- Spesifikasi bawaan adalah VRS berorientasi input. VRS dipilih karena skala RMU sangat beragam dan karena beras kepala berbentuk rasio, yang lebih tepat dipakai pada VRS. Skor CRS, efisiensi skala (CRS dibagi VRS), dan jenis skala usaha (skala optimal, terlalu kecil, terlalu besar, lewat DEA NIRS) ikut dihitung.
- Sensitivitas peringkat terhadap empat spesifikasi (CRS atau VRS, orientasi input atau output) dilaporkan pada halaman Model dan Validasi.
- Skor VRS membuat banyak RMU bernilai 1 (52 dari 100 pada data contoh). Peringkat unik dibuat dengan memecah seri memakai skor super-efisiensi CRS (Andersen dan Petersen), yang selalu layak dihitung.
- Aturan praktis jumlah DMU adalah minimal maksimum dari (input kali output) dan 3 kali (input ditambah output), yaitu 24 untuk 5 input dan 3 output. Seratus RMU memenuhinya; 300 RMU atau lebih membuat DEA lebih diskriminatif.
- Pada data contoh, tiga pengelompokan tenaga kerja (gender dan keluarga, sistem pembayaran, waktu kerja) menghasilkan total yang berbeda pada semua baris. Pada data nyata ketiganya semestinya sama; bila tidak, tentukan sumber total dengan `--labor-source` dan perbaiki data sumbernya.
- DEA bersifat relatif terhadap sampel dan peka terhadap pencilan. Pipeline melaporkan pencilan ekstrem pada variabel DEA, tetapi tidak menghapusnya.

### Pemilihan model

Model bawaan adalah gabungan sederhana: prediksi sama dengan 0,5 kali XGBoost ditambah 0,5 kali Elastic Net. XGBoost menangkap ambang dan interaksi; Elastic Net (regresi linier dengan penalti L1 dan L2, alpha dan rasio L1 dipilih lewat validasi silang internal) stabil pada sampel kecil dan banyak fitur. Bobot dibuat tetap agar tidak menambah derau pemilihan. Pilihan ini didasarkan pada studi simulasi, bukan asumsi.

Protokol studi: data produksi buatan dengan penentu efisiensi yang diketahui (adopsi dryer, color sorter, pangsa tenaga kerja tersertifikasi, kerja sama koperasi, gudang tertutup, interaksi husker dengan pangsa terampil, dan kapasitas gudang di atas median). Fitur diambil dari kolom data kuesioner contoh yang diacak per kolom. Efisiensi laten menentukan output produksi, lalu skor DEA VRS dihitung. Efek penentu dibuat linier pada sebagian replikasi dan berbentuk ambang dan interaksi pada sebagian lain. Setiap model dinilai dengan validasi silang bersarang terhadap skor DEA, dan peringkat prediksinya dibandingkan dengan efisiensi laten yang sebenarnya.

| Model | R² (n = 100) | Korelasi dengan efisiensi sebenarnya (n = 100) | R² (n = 300) | Korelasi dengan efisiensi sebenarnya (n = 300) |
|---|---|---|---|---|
| XGBoost saja | -0,029 | 0,143 | 0,100 | 0,447 |
| Elastic Net saja | 0,006 | 0,119 | 0,124 | 0,482 |
| Gabungan (bawaan) | 0,006 | 0,181 | 0,128 | 0,502 |
| Extra Trees | -0,040 | 0,193 | 0,083 | 0,392 |
| Rata-rata (tanpa model) | -0,024 | -0,104 | -0,007 | -0,096 |

Gabungan lebih baik daripada XGBoost saja pada R² di 16 dari 17 replikasi (11 replikasi n = 100 dan 6 replikasi n = 300) dan pada korelasi peringkat di 15 dari 17. Elastic Net saja unggul bila efeknya linier, tetapi turun bila efeknya berbentuk ambang. Skenario studi sengaja sederhana, sehingga hasil pada data Anda dapat berbeda. Karena itu halaman Model dan Validasi membandingkan ketiga keluarga pada data Anda, dan pipeline memberi saran model bila keluarga lain memberi R² minimal 0,03 lebih tinggi daripada model yang dipakai.

### Fitur model

Target adalah skor DEA. Fitur didefinisikan sebagai 69 faktor dalam delapan kelompok: profil RMU, kualifikasi tenaga kerja, penanganan gabah, teknologi dan umur mesin, pergudangan, rantai pasok, kerja sama, dan modal pinjaman. Faktor yang konstan pada data dibuang otomatis (68 faktor pada data contoh).

- Variabel yang dipakai pada DEA tidak dimasukkan lagi sebagai fitur. Pipeline memeriksanya otomatis pada setiap eksekusi (lihat pemeriksaan internal).
- Kualifikasi tenaga kerja secara bawaan dinyatakan sebagai rasio (pangsa terampil, tersertifikasi, dibayar bulanan, paruh waktu). Rasio ini memuat total tenaga kerja (input DEA) pada penyebutnya, sehingga asosiasinya dengan skor dapat bersifat mekanis. Pada data contoh, pangsa tenaga kerja terampil berkorelasi -0,55 dengan total tenaga kerja karena jumlah terampil diacak bebas dari total; faktor teratas pada SHAP data contoh adalah artefak ini, bukan temuan. Pipeline menandai gejala semacam ini pada laporan kualitas (faktor dengan korelasi mutlak minimal 0,5 terhadap variabel DEA). Opsi `--labor-features count` memakai jumlah orang sebagai gantinya. Komposisi gender dan hubungan keluarga tidak dipakai sebagai fitur.
- Pembelian gabah dan penjualan beras dinyatakan sebagai pangsa tiap saluran terhadap total, bukan volume mentah, agar tidak mencerminkan skala RMU.
- Teknologi memiliki dua kolom: ada atau tidak, dan umur mesin (kosong bila tidak ada). Silo dianggap ada bila tahun pemasangannya positif.
- Kategori (metode pengeringan, jenis gudang, sistem pembayaran, jenis konsumen) di-one-hot, dan SHAP dijumlahkan kembali per faktor.
- Variabel yang sengaja dikecualikan beserta alasannya dapat dibaca pada halaman Data dan Variabel. Contohnya kapasitas tiap mesin (sudah diwakili kapasitas mesin pada DEA), harga, biaya produksi, arus kas, dan seluruh kelompok Optimasi (mutu dan hasil produksi, yang merupakan keluaran).
- Kolom konstan dibuang otomatis.

### Validasi

- Validasi silang bersarang diulang 3 kali dengan pembagian lipatan berbeda: 5 lipatan luar untuk evaluasi dan 3 lipatan dalam untuk memilih hiperparameter XGBoost dari 30 kombinasi acak. Metrik adalah rata-rata antar pengulangan, disertai simpangan antar pengulangan dan antar lipatan, sehingga tidak bergantung pada satu pembagian data dan tidak optimistis karena pemilihan hiperparameter.
- Pembanding pada lipatan yang sama: XGBoost saja, Elastic Net saja, Random Forest, dan rata-rata (tanpa model). R² negatif berarti lebih buruk daripada menebak rata-rata.
- Uji permutasi (50 kali bawaan): skor efisiensi diacak untuk melihat apakah R² model yang dipakai melampaui yang diperoleh secara kebetulan. Uji ini memakai hiperparameter XGBoost tetap agar adil bagi data asli dan data acak.
- Status model: belum valid bila p uji permutasi minimal 0,05 atau R² validasi silang maksimal 0,05; lemah bila R² di bawah 0,30; cukup bila di bawah 0,60; baik bila 0,60 ke atas. Ambang ini adalah panduan praktis, bukan standar baku. Ubah di `model.verdict` bila diperlukan. Bila status belum valid, halaman Rekomendasi menahan hasil GA.
- Skor DEA dihitung dari seluruh sampel sebelum pembagian lipatan. Ini melekat pada pendekatan dua tahap DEA lalu pembelajaran mesin: target bukan fungsi RMU itu sendiri saja, melainkan juga RMU lain.

### SHAP

Kontribusi SHAP bersifat eksak untuk ketiga keluarga model: TreeSHAP bawaan XGBoost (`pred_contribs`), bentuk tertutup untuk model linier (koefisien dikalikan nilai terstandar), dan jumlah berbobot untuk model gabungan. Tidak diperlukan paket tambahan. Kontribusi XGBoost diverifikasi identik (selisih 0) dengan `shap.TreeExplainer` pada shap 0.54. Kontribusi kolom one-hot dan kolom teknologi dijumlahkan menjadi kontribusi per faktor. Pipeline juga memeriksa aditivitas: nilai dasar ditambah jumlah kontribusi harus sama dengan prediksi model. Stabilitas dilaporkan lewat simpangan pentingnya faktor antar model lipatan dan korelasi peringkat antar lipatan.

### Genetic Algorithm

- Gen adalah faktor yang dapat diubah (31 faktor pada data contoh): adopsi atau peremajaan mesin, praktik pengukuran dan pencatatan, metode pengeringan, jenis gudang, sistem pembayaran, kerja sama, nilai pinjaman, dan kualifikasi tenaga kerja. Faktor konteks (umur RMU, luas lahan, komposisi saluran, dan sebagainya) tetap pada nilai RMU yang dianalisis.
- Fitness adalah prediksi efisiensi (dipotong pada 1) dikurangi penalti 0,005 per satuan biaya perubahan. Bobot biaya (1 rendah, 2 sedang, 3 tinggi) bersifat ordinal dan dapat diubah pada `variables.py`.
- Per RMU, jumlah gen yang berubah dibatasi (5 bawaan), nilai numerik hanya digeser hingga 50 persen dari rentang persentil 5 sampai 95 data, mesin berumur kurang dari 5 tahun tidak disarankan diganti, dan praktik atau kerja sama hanya boleh ditambah, bukan dihentikan. Batas ini mencegah rekomendasi yang tidak realistis dan menjaga model tetap memprediksi di dalam rentang pengalamannya.
- Populasi awal diisi RMU itu sendiri, perubahan tunggal terbaik, dan kombinasinya. Operator: seleksi turnamen, crossover seragam, mutasi per tipe gen, elitisme, dan henti dini.
- Pemangkasan sadar ketidakpastian: model akhir dilatih ulang pada 15 sampel bootstrap, dan kenaikan prediksi tiap perubahan dihitung pada setiap model. Perubahan dipertahankan hanya bila rata-rata kenaikannya dikurangi 0,5 kali simpangan baku antar model masih melampaui penalti biaya. Simpangan baku itu ditampilkan sebagai galat baku di samping tiap kenaikan.
- Kenaikan tiap perubahan adalah selisih prediksi bila perubahan itu dicabut dari kombinasi. Estimasi skor baru adalah skor DEA aktual ditambah selisih prediksi (maksimum 1); ini perkiraan, bukan hasil hitung ulang DEA.
- Kombinasi optimal global dicari pada RMU prototipe (median untuk numerik, modus untuk biner dan kategorik) tanpa batas jumlah perubahan dan tanpa batas arah.

Kualitas rekomendasi diuji pada data buatan dengan penentu efisiensi yang diketahui (protokol seperti pada pemilihan model; 8 replikasi, masing-masing 30 RMU). Perubahan dinilai benar bila menaikkan efisiensi sebenarnya lebih dari 0,002 menurut fungsi penentu yang diketahui.

| Varian | Perubahan per RMU (n = 100) | Presisi (n = 100) | Kenaikan sebenarnya (n = 100) | Perubahan per RMU (n = 300) | Presisi (n = 300) | Kenaikan sebenarnya (n = 300) |
|---|---|---|---|---|---|---|
| Tanpa bootstrap | 0,51 | 0,52 | +0,018 | 1,57 | 0,73 | +0,052 |
| Dengan bootstrap, kappa 0,5 (bawaan) | 0,17 | 0,71 | +0,008 | 1,08 | 0,88 | +0,046 |
| Dengan bootstrap, kappa 1 | 0,05 | 0,67 | +0,003 | 0,94 | 0,95 | +0,043 |

Pada n = 300, pemangkasan bootstrap menaikkan presisi dari 0,73 menjadi 0,88 dengan mempertahankan 87 persen kenaikan sebenarnya. Pada n = 100 sinyal sulit dibedakan dari derau sehingga rekomendasi memang sedikit. Pada uji nol (tanpa penentu efisiensi sama sekali), tidak ada varian yang menyarankan perubahan. Bootstrap mengendalikan variabilitas sampling dari kenaikan, bukan seleksi di antara puluhan faktor kandidat. Perlindungan terhadap pola kebetulan lintas faktor datang dari status validitas model, sehingga rekomendasi ditahan bila model belum valid.

## Skema `public/data.json`

| Kunci | Isi |
|---|---|
| `meta` | Berkas sumber, jumlah RMU, versi pustaka, durasi, penanda data simulasi, hasil pemeriksaan internal |
| `config` | Parameter yang dipakai pada eksekusi |
| `groups`, `variables` | Kelompok faktor; peran setiap kolom kuesioner; faktor model; faktor yang dibuang |
| `quality` | Ringkasan dan temuan kualitas data (termasuk diagnostik ketergantungan DEA), catatan pembersihan, RMU yang dikeluarkan dari DEA |
| `dea` | Definisi input dan output, ringkasan skor, sensitivitas spesifikasi |
| `rmus` | Per RMU: input dan output DEA, skor DEA dan peringkat, patokan, prediksi model (akhir dan out-of-fold), hasil GA beserta galat baku |
| `model` | Keluarga model, hiperparameter XGBoost dan Elastic Net, tabel validasi silang, hasil per lipatan dan pengulangan, uji permutasi, status validitas, saran model |
| `shap` | Faktor terurut menurut pengaruh, kelompok, matriks nilai SHAP dan kode tampilan (baris sama dengan urutan `rmus`) |
| `ga` | Parameter, gen, kombinasi optimal global beserta riwayat konvergensi, tabel prioritas, ringkasan |

## Deployment

Dashboard adalah situs statis. Pada Vercel atau Netlify, build command `npm run build` dan output directory `dist` (sudah diatur pada `vercel.json`). Berkas `public/data.json` harus ikut di-commit; pipeline Python dijalankan secara lokal, bukan pada server build.

## Pemeriksaan internal dan pengujian

Setiap eksekusi pipeline menjalankan pemeriksaan otomatis yang hasilnya tampil pada halaman Model dan Validasi:

- Variabel DEA tidak dipakai ulang sebagai fitur.
- Skor DEA berada pada rentang (0, 1] dan minimal satu RMU efisien.
- Skor CRS cocok dengan bentuk pengali DEA (dualitas kuat).
- Aditivitas SHAP untuk model yang dipakai.
- GA tidak menurunkan prediksi dan tidak melebihi batas jumlah perubahan.

Selain itu, selama pengembangan dilakukan pengujian berikut:

- Pada target buatan yang sengaja bergantung pada pangsa tenaga kerja tersertifikasi, dryer, color sorter, dan kerja sama koperasi, pipeline memperoleh R² validasi silang sekitar 0,65 sampai 0,71 (uji permutasi signifikan), SHAP menempatkan keempat faktor itu di peringkat teratas, dan GA menyarankan pemasangan dryer dan color sorter serta peningkatan pangsa tenaga kerja tersertifikasi pada RMU yang belum memilikinya. Pada data contoh sinyal itu memang tidak ada.
- Studi simulasi Monte Carlo pada bagian pemilihan model dan Genetic Algorithm di atas.
- Pipeline dijalankan pada kedua kombinasi pustaka di atas dan menghasilkan skor DEA yang sama (52 RMU efisien, rata-rata 0,9393 pada data contoh), dan dua eksekusi berturut-turut pada pustaka yang sama menghasilkan keluaran yang identik.
- Pipeline dijalankan pada CSV dengan 6 persen sel kosong, nilai negatif, ID berulang, isian Ya/Tidak, dan variasi huruf kategori, dan selesai dengan laporan kualitas yang sesuai.

## Batasan dan catatan interpretasi

- SHAP dan GA menjelaskan model prediksi, sehingga hubungan yang ditemukan adalah asosiasi, bukan sebab akibat. Rekomendasi perlu ditelaah pakar dan idealnya diuji lapangan.
- Gunakan SHAP dan rekomendasi hanya bila status model Cukup atau Baik. Pada status Belum valid, plot dependensi tetap dapat tampak rapi karena model menghafal data; jangan menafsirkannya.
- Dengan sampel kecil (seratusan RMU) dan puluhan fitur, semua model rawan menghafal dan sinyal sedang pun sulit ditangkap. Data yang lebih banyak (300 RMU atau lebih) akan memperbaiki DEA dan model.
- Skor DEA memiliki massa pada nilai 1 sehingga regresi pada target ini lebih sulit. Alternatifnya antara lain target super-efisiensi atau DEA dengan koreksi bias; keduanya dapat ditambahkan di `dea.py` dan `build_data.py`.
- Fitur berbentuk rasio dengan variabel DEA pada penyebut dapat berasosiasi secara mekanis dengan skor. Tinjau peringatan pada laporan kualitas.
- Bobot biaya perubahan GA bersifat ordinal, bukan rupiah. Bila tersedia estimasi biaya nyata, ganti dengan biaya tersebut.
- Rendemen, pencilan, dan konsistensi internal kuesioner sangat memengaruhi DEA. Perbaiki data sumber, bukan hanya aturan pembersihan.
- Studi simulasi memakai skenario yang disederhanakan; hasilnya menunjukkan arah, bukan jaminan untuk data nyata.

## Pemecahan masalah

| Gejala | Penyebab dan solusi |
|---|---|
| Dashboard menampilkan "Gagal memuat data" | `public/data.json` belum ada. Jalankan `npm run build-data`. |
| `Kolom wajib tidak ditemukan pada berkas` | Header Excel berbeda dari yang diharapkan. Samakan header atau ubah `raw_columns.py`; pesan galat menyebut kolom yang mirip. |
| `Sheet '...' tidak ditemukan` | Sesuaikan `--sheet` dengan nama sheet pada berkas. |
| `python` tidak dikenali | Pada Linux atau macOS gunakan `python3`. Pada Windows pastikan Python ada di PATH atau aktifkan virtual environment. |
| Aktivasi `.venv` ditolak PowerShell | Jalankan `Set-ExecutionPolicy -Scope Process Bypass`, lalu aktifkan ulang. |
| Pipeline berhenti dengan kode keluar 2 | Ada pemeriksaan internal yang gagal; lihat baris bertanda GAGAL pada keluaran dan halaman Model dan Validasi. |
| Halaman Rekomendasi menampilkan "Rekomendasi ditahan" | Status model Belum valid. Tambah data atau perbaiki kualitasnya; atau tampilkan sebagai ilustrasi dengan tombol yang tersedia. |
| Ada saran model pada halaman Model dan Validasi | Keluarga model lain memberi R² lebih tinggi pada data Anda. Jalankan ulang dengan `--model` yang disarankan. |
| CSV unduhan menumpuk dalam satu kolom di Excel | Buka lewat Data, From Text/CSV, dan pilih pemisah koma (UTF-8). |
| Banyak RMU dikeluarkan dari DEA | Variabel DEA kosong atau tidak positif; periksa daftar pada tab Kualitas Data. |
