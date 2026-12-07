"""Pengujian otomatis route dan alur database SmartPOS.

Jalankan dari folder project dengan: python -m unittest discover -s tests -v
"""

import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

import app as smartpos
import init_db


PROJECT_DIR = Path(__file__).resolve().parents[1]


class SmartPOSTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        self.database_path = self.temp_path / "test_smartpos.db"
        self.export_dir = self.temp_path / "exports"
        self.backup_dir = self.temp_path / "backups"
        self.export_dir.mkdir()
        self.backup_dir.mkdir()

        # Buat database baru dan isi seed data awal untuk setiap test.
        with patch.object(init_db, "DATABASE_PATH", self.database_path), patch.object(
            init_db, "DATABASE_DIR", self.temp_path
        ):
            init_db.initialize_database()

        self.original_get_db = smartpos.get_db_connection
        self.original_export_dir = smartpos.EXPORT_DIR
        self.original_backup_dir = smartpos.BACKUP_DIR
        smartpos.get_db_connection = self.get_connection
        smartpos.EXPORT_DIR = self.export_dir
        smartpos.BACKUP_DIR = self.backup_dir
        smartpos.app.config.update(TESTING=True)
        self.client = smartpos.app.test_client()

    def tearDown(self):
        smartpos.get_db_connection = self.original_get_db
        smartpos.EXPORT_DIR = self.original_export_dir
        smartpos.BACKUP_DIR = self.original_backup_dir
        self.temp_dir.cleanup()

    def get_connection(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def fetch_one(self, query, params=()):
        connection = self.get_connection()
        try:
            return connection.execute(query, params).fetchone()
        finally:
            connection.close()

    def test_seed_can_run_repeatedly_without_duplicates(self):
        before_categories = self.fetch_one("SELECT COUNT(*) AS n FROM kategori")["n"]
        before_products = self.fetch_one("SELECT COUNT(*) AS n FROM produk")["n"]
        with patch.object(init_db, "DATABASE_PATH", self.database_path), patch.object(
            init_db, "DATABASE_DIR", self.temp_path
        ):
            init_db.initialize_database()
            init_db.initialize_database()
        self.assertEqual(before_categories, self.fetch_one("SELECT COUNT(*) AS n FROM kategori")["n"])
        self.assertEqual(before_products, self.fetch_one("SELECT COUNT(*) AS n FROM produk")["n"])

    def test_dashboard_and_all_main_pages_open(self):
        for path in ("/", "/produk", "/kategori", "/kasir", "/transaksi", "/backup"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_product_create_duplicate_edit_and_delete(self):
        category_id = self.fetch_one("SELECT id FROM kategori WHERE nama_kategori = 'Makanan'")["id"]
        data = {
            "kode_produk": "TEST100", "nama_produk": "Biskuit Uji",
            "kategori_id": str(category_id), "harga": "9000", "stok": "14",
        }
        response = self.client.post("/produk/tambah", data=data, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        created = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'TEST100'")
        self.assertIsNotNone(created)

        # Kode produk yang sama harus ditolak oleh UNIQUE constraint.
        response = self.client.post("/produk/tambah", data=data, follow_redirects=True)
        self.assertIn("Kode produk sudah digunakan", response.get_data(as_text=True))
        self.assertEqual(
            self.fetch_one("SELECT COUNT(*) AS n FROM produk WHERE kode_produk = 'TEST100'")["n"], 1
        )

        response = self.client.post(
            f"/produk/edit/{created['id']}",
            data={"nama_produk": "Biskuit Revisi", "kategori_id": str(category_id), "harga": "10000", "stok": "20"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        updated = self.fetch_one("SELECT * FROM produk WHERE id = ?", (created["id"],))
        self.assertEqual(updated["nama_produk"], "Biskuit Revisi")
        self.assertEqual(updated["harga"], 10000)

        response = self.client.post(f"/produk/hapus/{created['id']}", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.fetch_one("SELECT id FROM produk WHERE id = ?", (created["id"],)))

    def test_search_and_category_filter(self):
        search = self.client.get("/produk?q=Kopi")
        search_html = search.get_data(as_text=True)
        self.assertIn("Kopi Susu", search_html)
        self.assertNotIn("Americano", search_html)

        category_id = self.fetch_one("SELECT id FROM kategori WHERE nama_kategori = 'Makanan'")["id"]
        category = self.client.get(f"/produk?kategori={category_id}")
        category_html = category.get_data(as_text=True)
        self.assertIn("Roti Cokelat", category_html)
        self.assertNotIn("Kopi Susu", category_html)

    def test_price_range_filter(self):
        response = self.client.get("/produk?harga_min=5000&harga_maks=10000")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Roti Cokelat", html)
        self.assertNotIn("Kopi Susu", html)

        invalid = self.client.get("/produk?harga_min=20000&harga_maks=10000")
        self.assertIn("Harga minimum tidak boleh lebih besar", invalid.get_data(as_text=True))

    def test_checkout_multiple_products_and_reduce_stock(self):
        first = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        second = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD002'")
        response = self.client.post(
            "/kasir/checkout", data={"items": f"{first['id']}:2,{second['id']}:1", "jumlah_bayar": "50000"},
            follow_redirects=False,
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            self.fetch_one("SELECT stok FROM produk WHERE id = ?", (first["id"],))["stok"],
            first["stok"] - 2,
        )
        self.assertEqual(
            self.fetch_one("SELECT stok FROM produk WHERE id = ?", (second["id"],))["stok"],
            second["stok"] - 1,
        )
        self.assertEqual(self.fetch_one("SELECT COUNT(*) AS n FROM detail_transaksi")["n"], 2)

    def test_insufficient_stock_rejects_checkout(self):
        product = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        response = self.client.post(
            "/kasir/checkout", data={"items": f"{product['id']}:{product['stok'] + 1}", "jumlah_bayar": "9999999"},
            follow_redirects=True,
        )
        self.assertIn("tidak mencukupi", response.get_data(as_text=True))
        self.assertEqual(self.fetch_one("SELECT COUNT(*) AS n FROM transaksi")["n"], 0)
        self.assertEqual(
            self.fetch_one("SELECT stok FROM produk WHERE id = ?", (product["id"],))["stok"], product["stok"]
        )

    def test_insufficient_payment_rejects_checkout(self):
        product = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        response = self.client.post(
            "/kasir/checkout", data={"items": f"{product['id']}:1", "jumlah_bayar": "1000"},
            follow_redirects=True,
        )
        self.assertIn("pembayaran kurang", response.get_data(as_text=True))
        self.assertEqual(self.fetch_one("SELECT COUNT(*) AS n FROM transaksi")["n"], 0)
        self.assertEqual(
            self.fetch_one("SELECT stok FROM produk WHERE id = ?", (product["id"],))["stok"], product["stok"]
        )

    def test_rollback_reverts_header_details_and_stock_after_mid_transaction_error(self):
        first = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        second = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD002'")
        connection = self.get_connection()
        connection.execute(
            f"""CREATE TRIGGER force_detail_error BEFORE INSERT ON detail_transaksi
                WHEN NEW.produk_id = {second['id']}
                BEGIN SELECT RAISE(ABORT, 'simulasi kegagalan detail'); END;"""
        )
        connection.commit()
        connection.close()

        response = self.client.post(
            "/kasir/checkout", data={"items": f"{first['id']}:1,{second['id']}:1", "jumlah_bayar": "50000"},
            follow_redirects=True,
        )
        self.assertIn("simulasi kegagalan detail", response.get_data(as_text=True))
        self.assertEqual(self.fetch_one("SELECT COUNT(*) AS n FROM transaksi")["n"], 0)
        self.assertEqual(self.fetch_one("SELECT COUNT(*) AS n FROM detail_transaksi")["n"], 0)
        self.assertEqual(self.fetch_one("SELECT stok FROM produk WHERE id = ?", (first["id"],))["stok"], first["stok"])
        self.assertEqual(self.fetch_one("SELECT stok FROM produk WHERE id = ?", (second["id"],))["stok"], second["stok"])

    def create_test_sale(self, product_quantities, paid_extra=10000):
        items = []
        total = 0
        for product_id, quantity in product_quantities:
            product = self.fetch_one("SELECT * FROM produk WHERE id = ?", (product_id,))
            items.append(f"{product_id}:{quantity}")
            total += product["harga"] * quantity
        response = self.client.post(
            "/kasir/checkout", data={"items": ",".join(items), "jumlah_bayar": str(total + paid_extra)}
        )
        self.assertEqual(response.status_code, 302)

    def test_detail_keeps_snapshot_name_and_price(self):
        product = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        self.create_test_sale([(product["id"], 1)])
        transaction = self.fetch_one("SELECT * FROM transaksi ORDER BY id DESC LIMIT 1")
        connection = self.get_connection()
        connection.execute(
            "UPDATE produk SET nama_produk = ?, harga = ? WHERE id = ?",
            ("Nama Produk Baru", 99000, product["id"]),
        )
        connection.commit()
        connection.close()
        response = self.client.get(f"/transaksi/{transaction['id']}")
        html = response.get_data(as_text=True)
        self.assertIn("Kopi Susu", html)
        self.assertIn("Rp15.000", html)
        self.assertNotIn("Nama Produk Baru", html)

    def test_best_seller_query_uses_sales_quantities(self):
        product_ids = {
            code: self.fetch_one("SELECT id FROM produk WHERE kode_produk = ?", (code,))["id"]
            for code in ("PRD001", "PRD002", "PRD003")
        }
        self.create_test_sale([(product_ids["PRD001"], 4)])
        self.create_test_sale([(product_ids["PRD002"], 2)])
        self.create_test_sale([(product_ids["PRD003"], 5)])
        response = self.client.get("/")
        html = response.get_data(as_text=True)
        self.assertLess(html.index("Air Mineral"), html.index("Kopi Susu"))
        self.assertLess(html.index("Kopi Susu"), html.index("Americano"))

    def test_excel_export_has_three_sheets_and_product_recap(self):
        product = self.fetch_one("SELECT * FROM produk WHERE kode_produk = 'PRD001'")
        self.create_test_sale([(product["id"], 3)])
        response = self.client.get("/transaksi/export")
        self.assertEqual(response.status_code, 200)
        workbook = load_workbook(io.BytesIO(response.data), data_only=False)
        self.assertEqual(workbook.sheetnames, ["Ringkasan Transaksi", "Detail Penjualan", "Rekap per Produk"])
        sheet = workbook["Rekap per Produk"]
        self.assertEqual(sheet["B2"].value, "Kopi Susu")
        self.assertEqual(sheet["C2"].value, 3)
        self.assertEqual(sheet["D2"].value, 45000)
        workbook.close()
        response.close()

    def test_backup_can_be_created_and_downloaded(self):
        response = self.client.post("/backup/create", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        backups = list(self.backup_dir.glob("*.db"))
        self.assertEqual(len(backups), 1)
        download = self.client.get(f"/backup/download/{backups[0].name}")
        self.assertEqual(download.status_code, 200)
        self.assertGreater(len(download.data), 0)
        download.close()
        response.close()
        copied = sqlite3.connect(backups[0])
        try:
            integrity = copied.execute("PRAGMA integrity_check").fetchone()[0]
            self.assertEqual(integrity, "ok")
        finally:
            copied.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
