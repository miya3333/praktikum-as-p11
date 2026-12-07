# SmartPOS — Sistem Kasir Berbasis Flask dan SQLite

SmartPOS adalah aplikasi Point of Sale (POS) sederhana untuk mengelola kategori, produk, stok, transaksi penjualan, laporan Excel, dan backup database. Aplikasi dikembangkan dari project praktikum awal dengan Flask, SQLite (`sqlite3`), SQL langsung, Jinja2, dan CSS buatan sendiri.

## 1. Identitas Mahasiswa

| Keterangan    | Isi               |
| ------------- | ----------------- |
| Nama aplikasi | SmartPOS          |
| Mata kuliah   | Automation System |

| Nama             | NIM       |
| ---------------- | --------- |
| Aldi Hermansyah  | 312310200 |
| Andrian Lusmana  | 312310199 |
| Dzikry Eza Yusuf | 312310731 |

## 2. Teknologi dan Ketentuan Teknis

- Python dan Flask untuk aplikasi web lokal.
- SQLite melalui modul bawaan `sqlite3`, tanpa SQLAlchemy atau ORM.
- Query SQL langsung dengan parameterized query (`?`).
- HTML, Jinja2, CSS buatan sendiri, dan JavaScript Vanilla.
- OpenPyXL untuk membuat laporan Excel.
- Harga produk dan transaksi disimpan sebagai `INTEGER` Rupiah.
- Aplikasi berjalan pada `http://127.0.0.1:5000`.

## 3. Fitur Aplikasi

### Fitur dasar project awal

1. Dashboard jumlah produk, total stok, transaksi hari ini, pendapatan hari ini, peringatan stok rendah, dan transaksi terbaru.
2. CRUD kategori dan produk.
3. Pencarian produk berdasarkan kode atau nama, filter kategori, filter stok rendah, serta pengurutan produk.
4. Kasir dengan keranjang multi-produk, perhitungan total dan kembalian.
5. Validasi stok dan pembayaran pada backend.
6. Penyimpanan transaksi dan detail transaksi menggunakan `commit()` serta `rollback()`.
7. Riwayat transaksi, filter kode dan tanggal, serta detail/struk transaksi.
8. Ekspor laporan transaksi ke Excel.
9. Backup dan unduh database menggunakan `sqlite3.Connection.backup()`.

### Tiga pengembangan tambahan

| No. | Pengembangan                            | Implementasi                                                                                                                                                                                                |
| --- | --------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Filter produk berdasarkan rentang harga | Halaman Produk menerima harga minimum dan maksimum. Kondisi SQL menggunakan `p.harga >= ?` dan `p.harga <= ?`, dengan validasi bilangan nonnegatif serta pemeriksaan harga minimum tidak melebihi maksimum. |
| 2   | Lima produk terlaris                    | Dashboard menghitung total jumlah terjual dengan `SUM(d.jumlah)`, `GROUP BY`, `ORDER BY`, dan `LIMIT 5`. `LEFT JOIN` membuat produk yang belum terjual tetap dapat ditampilkan dengan total nol.            |
| 3   | Rekap penjualan per produk pada Excel   | Export Excel memiliki worksheet tambahan **Rekap per Produk** berisi nama produk, total unit terjual, dan total pendapatan. Rekap mengikuti filter transaksi yang sedang dipilih.                           |

### Pengembangan tampilan dan pengalaman pengguna

- Identitas visual SmartPOS menggunakan warna navy dan teal dengan komponen serta tipografi konsisten.
- Sidebar navigasi, dashboard ringkas, tabel responsif, dan form dengan label yang jelas.
- Pesan berhasil/gagal tampil di dalam halaman dan dapat ditutup.
- Konfirmasi penghapusan menggunakan dialog di halaman, bukan `window.confirm()`.
- Halaman memiliki empty state ketika data tidak tersedia.
- Halaman kasir menyediakan kontrol tambah/kurang kuantitas, pembatasan berdasarkan stok, total, dan estimasi kembalian.
- CSS dan JavaScript disimpan lokal; tampilan tidak bergantung pada CDN.

## 4. Struktur Folder

```text
SmartPOS_Final/
├── app.py
├── database.py
├── init_db.py
├── schema.sql
├── requirements.txt
├── README.md
├── database/
│   └── smartpos.db
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── produk.html
│   ├── produk_form.html
│   ├── kategori.html
│   ├── kasir.html
│   ├── transaksi.html
│   ├── transaksi_detail.html
│   └── backup.html
├── static/
│   ├── css/style.css
│   └── js/script.js
├── exports/
│   └── contoh_laporan_penjualan.xlsx
├── backups/
│   └── contoh_backup_smartpos.db
├── tests/
│   └── test_app.py
└── dokumentasi/
    ├── screenshot/
    └── hasil_pengujian.md
```

## 5. Struktur Database dan Relasi

| Tabel              | Fungsi                                                                                           |
| ------------------ | ------------------------------------------------------------------------------------------------ |
| `kategori`         | Menyimpan kategori produk.                                                                       |
| `produk`           | Menyimpan kode, nama, kategori, harga, dan stok produk.                                          |
| `transaksi`        | Menyimpan kode transaksi, tanggal, total, pembayaran, dan kembalian.                             |
| `detail_transaksi` | Menyimpan produk dalam transaksi, snapshot nama produk dan harga satuan, jumlah, serta subtotal. |

Relasi: `kategori 1—N produk`, `transaksi 1—N detail_transaksi`, dan `produk 1—N detail_transaksi`.

Harga dan nama produk disimpan kembali pada `detail_transaksi` sebagai snapshot. Karena itu, perubahan nama atau harga produk pada katalog tidak mengubah informasi historis transaksi.

## 6. Query SQL Penting

### Pencarian dan filter rentang harga

```sql
SELECT p.*, k.nama_kategori
FROM produk p
INNER JOIN kategori k ON k.id = p.kategori_id
WHERE p.harga >= ? AND p.harga <= ?
ORDER BY p.harga ASC;
```

Nilai filter diberikan sebagai parameter terpisah, bukan digabungkan langsung ke teks SQL.

### Lima produk terlaris

```sql
SELECT p.id, p.kode_produk, p.nama_produk,
       COALESCE(SUM(d.jumlah), 0) AS total_terjual,
       COALESCE(SUM(d.subtotal), 0) AS total_pendapatan
FROM produk p
LEFT JOIN detail_transaksi d ON d.produk_id = p.id
GROUP BY p.id, p.kode_produk, p.nama_produk
ORDER BY total_terjual DESC, total_pendapatan DESC
LIMIT 5;
```

Query tersebut menggabungkan data produk dan detail penjualan, menjumlahkan kuantitas, mengelompokkan per produk, lalu membatasi hasil menjadi lima baris.

### Rekap penjualan per produk untuk Excel

```sql
SELECT d.nama_produk,
       SUM(d.jumlah) AS total_terjual,
       SUM(d.subtotal) AS total_pendapatan
FROM detail_transaksi d
INNER JOIN transaksi t ON t.id = d.transaksi_id
WHERE t.id IN (?, ?, ...)
GROUP BY d.produk_id, d.nama_produk
ORDER BY total_terjual DESC, total_pendapatan DESC;
```

Daftar ID transaksi berasal dari hasil filter transaksi. Placeholder `?` tetap digunakan untuk seluruh nilai ID.

### JOIN untuk daftar produk

```sql
SELECT p.*, k.nama_kategori
FROM produk p
INNER JOIN kategori k ON p.kategori_id = k.id;
```

### Atomicity pada checkout

Checkout diawali dengan `BEGIN IMMEDIATE`. Aplikasi memeriksa kembali produk dan stok di database, membuat header transaksi dan detail transaksi, lalu mengurangi stok. Seluruh perubahan disimpan dengan `commit()` ketika semua langkah berhasil. Jika salah satu langkah gagal, `rollback()` membatalkan perubahan dalam transaksi tersebut.

## 7. Cara Instalasi dan Menjalankan

### Windows (PowerShell)

Buka terminal pada folder project, lalu jalankan:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Apabila PowerShell menolak aktivasi script, jalankan perintah berikut pada terminal yang sama, kemudian ulangi aktivasi:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python init_db.py
python app.py
```

Buka browser pada alamat **http://127.0.0.1:5000**.

File `database/smartpos.db` disertakan dengan data contoh dan lima transaksi demonstrasi agar dashboard serta laporan dapat langsung dilihat. `init_db.py` dapat dijalankan lebih dari satu kali. Seed menggunakan `INSERT OR IGNORE` dan constraint `UNIQUE`, sehingga kategori serta produk bawaan tidak digandakan. Untuk benar-benar menguji pembuatan database dari kondisi awal, tutup aplikasi, pindahkan atau hapus `database/smartpos.db`, kemudian jalankan `python init_db.py`.

## 8. Cara Menguji Fitur Utama

### Uji melalui antarmuka

1. Buka menu **Produk**, tambah produk, ubah data, lalu hapus produk yang belum memiliki riwayat transaksi.
2. Masukkan kode produk yang sama untuk memastikan duplikasi ditolak.
3. Coba pencarian nama/kode, kategori, stok rendah, pengurutan, dan filter harga minimum/maksimum.
4. Buka menu **Kasir**, masukkan lebih dari satu produk, lalu lakukan checkout.
5. Coba checkout dengan stok lebih besar daripada yang tersedia dan pembayaran lebih kecil daripada total.
6. Buka **Riwayat Transaksi** untuk memeriksa detail, nama, dan harga snapshot.
7. Ekspor Excel dan periksa worksheet Ringkasan Transaksi, Detail Penjualan, serta Rekap per Produk.
8. Buka **Backup Database**, buat backup, lalu unduh file `.db`.

### Uji otomatis

```bash
python -m unittest discover -s tests -v
```

Pengujian otomatis mencakup seed berulang, akses menu utama, CRUD, kode duplikat, pencarian, filter kategori dan harga, checkout multi-produk, stok tidak cukup, pembayaran kurang, rollback saat kegagalan di tengah transaksi, snapshot transaksi, peringkat produk terlaris, export Excel, dan backup database.

**Hasil eksekusi terakhir: 13 test lulus (13/13), tanpa kegagalan.** Rincian terminal tersedia pada `dokumentasi/hasil_pengujian_output.txt`.

## 9. Bukti Pengujian dan Screenshot

Screenshot antarmuka dan ringkasan hasil pengujian disimpan pada folder `dokumentasi/`.

| File screenshot            | Isi                                           |
| -------------------------- | --------------------------------------------- |
| `01_dashboard.png`         | Dashboard dan lima produk terlaris            |
| `02_filter_harga.png`      | Form filter rentang harga dan hasil pencarian |
| `03_kasir_keranjang.png`   | Kasir dengan beberapa produk di keranjang     |
| `04_riwayat_transaksi.png` | Daftar transaksi                              |
| `05_kategori.png`          | Pengelolaan kategori                          |
| `06_detail_transaksi.png`  | Rincian dan struk transaksi                   |
| `07_backup_database.png`   | Riwayat file backup                           |
| `08_dashboard_mobile.png`  | Tampilan dashboard pada layar ponsel          |

Contoh workbook (`exports/contoh_laporan_penjualan.xlsx`) dan backup database (`backups/contoh_backup_smartpos.db`) turut disertakan.

## 10. Jawaban Pertanyaan Refleksi

**1. Mengapa harga pada detail_transaksi perlu disimpan ulang?**
Agar transaksi menyimpan harga pada saat pembelian. Jika harga produk di katalog berubah, riwayat transaksi lama tetap menunjukkan harga yang benar saat transaksi dilakukan.

**2. Apa perbedaan commit() dan rollback()?**
`commit()` menyimpan perubahan transaksi database secara permanen. `rollback()` membatalkan perubahan yang belum di-commit apabila terjadi kegagalan.

**3. Mengapa input pengguna harus menggunakan parameterized query?**
Parameterized query memisahkan perintah SQL dari nilai input. Cara ini mengurangi risiko SQL injection dan mencegah input diperlakukan sebagai bagian dari perintah SQL.

**4. Mengapa stok harus diperiksa ulang di backend?**
Validasi pada tampilan dapat dilewati atau datanya sudah berubah. Backend harus membaca stok terkini dan memeriksa kecukupannya sebelum menyimpan transaksi agar stok tidak menjadi negatif.

**5. Apa manfaat INNER JOIN pada aplikasi ini?**
`INNER JOIN` menggabungkan baris yang memiliki relasi pada dua tabel. Contohnya, daftar produk dapat menampilkan nama kategori dari tabel `kategori` bersama data produk.

**6. Apa risiko menyalin database aktif menggunakan copy file biasa?**
Ketika database sedang digunakan atau ditulis, penyalinan file secara langsung berisiko menghasilkan salinan yang tidak konsisten. `sqlite3.Connection.backup()` dirancang untuk membuat salinan database secara aman.

**7. Fitur apa yang paling sulit dibuat dan mengapa?**
Bagian checkout dan rollback merupakan bagian paling kritis karena satu transaksi melibatkan beberapa tabel dan perubahan stok. Semua proses harus berhasil bersama-sama atau dibatalkan seluruhnya agar data tidak setengah tersimpan.

**8. Jika aplikasi dikembangkan untuk banyak kasir, apa yang perlu diperbaiki?**
Aplikasi perlu memiliki autentikasi dan role kasir/admin, pencatatan pengguna pada setiap transaksi, pengelolaan akses, penanganan transaksi bersamaan, mekanisme sinkronisasi data, serta database dan deployment yang sesuai untuk penggunaan multi-user. Versi praktikum ini masih ditujukan untuk penggunaan lokal.

## 11. Kendala dan Solusi

| Kendala                                      | Solusi                                                                                                        |
| -------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Kode produk duplikat                         | Constraint `UNIQUE` pada `kode_produk` dan penanganan `sqlite3.IntegrityError`.                               |
| Stok dapat berubah ketika checkout           | Stok diperiksa ulang di backend setelah `BEGIN IMMEDIATE`, lalu dikurangi dengan query bersyarat `stok >= ?`. |
| Proses transaksi gagal di tengah jalan       | `rollback()` membatalkan header transaksi, detail, dan perubahan stok yang belum di-commit.                   |
| Harga produk dapat berubah setelah transaksi | Nama dan harga disimpan sebagai snapshot pada `detail_transaksi`.                                             |
| Laporan sulit dianalisis per produk          | Ditambahkan worksheet **Rekap per Produk** pada file Excel.                                                   |
