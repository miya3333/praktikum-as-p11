# Hasil Pengujian SmartPOS

**Tanggal pengujian:** 25 November 2026  
**Lingkungan uji:** Python 3.13.5, Flask 3.1.3, SQLite, OpenPyXL 3.1.5.  
**Metode:** pengujian otomatis menggunakan `unittest` dan Flask test client pada database sementara. Pengujian tidak mengubah database contoh yang digunakan aplikasi.

**Hasil eksekusi: 13 test lulus dari 13 test (100%), tanpa error.** Output terminal lengkap terdapat pada `hasil_pengujian_output.txt`.

| ID | Skenario | Hasil yang diharapkan |
|---|---|---|
| TC-01 | Database dibuat dari schema dan seed dijalankan | Tabel serta data awal tersedia |
| TC-02 | Seed dijalankan berulang | Jumlah kategori dan produk tidak bertambah |
| TC-03 | Semua menu utama diakses | HTTP 200 tanpa error |
| TC-04 | Produk ditambah, diubah, dan dihapus | CRUD berhasil |
| TC-05 | Kode produk duplikat dimasukkan | Data duplikat ditolak |
| TC-06 | Filter harga minimum dan maksimum | Hanya produk dalam rentang harga yang tampil |
| TC-07 | Checkout dengan beberapa produk | Transaksi dan detail tersimpan, stok berkurang |
| TC-08 | Checkout melebihi stok | Transaksi ditolak dan stok tidak berubah |
| TC-09 | Pembayaran kurang | Transaksi ditolak dan stok tidak berubah |
| TC-10 | Kegagalan dipaksakan saat insert detail kedua | Header, detail, dan perubahan stok di-rollback |
| TC-11 | Nama/harga katalog diubah setelah transaksi | Detail transaksi tetap menampilkan snapshot lama |
| TC-12 | Dashboard produk terlaris | Urutan mengikuti total kuantitas terjual |
| TC-13 | Export Excel | Workbook memiliki tiga worksheet dan rekap per produk |
| TC-14 | Buat dan unduh backup | File backup tersedia dan lolos `PRAGMA integrity_check` |

Hasil aktual dicatat dari eksekusi perintah:

```bash
python -m unittest discover -s tests -v
```

Screenshot aplikasi disimpan pada folder `screenshot/`: dashboard, filter harga, keranjang kasir, riwayat transaksi, kategori, detail transaksi, backup database, dan dashboard mobile.
