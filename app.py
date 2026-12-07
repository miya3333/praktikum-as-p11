"""SmartPOS - aplikasi Point of Sale berbasis Flask dan SQLite."""

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from database import BASE_DIR, DATABASE_PATH, get_db_connection

app = Flask(__name__)
app.secret_key = os.environ.get("SMARTPOS_SECRET_KEY", "smartpos-development-key")
EXPORT_DIR = BASE_DIR / "exports"
BACKUP_DIR = BASE_DIR / "backups"
EXPORT_DIR.mkdir(exist_ok=True)
BACKUP_DIR.mkdir(exist_ok=True)


@app.template_filter("rupiah")
def rupiah(value):
    """Format bilangan INTEGER menjadi mata uang Rupiah."""
    return f"Rp{int(value or 0):,}".replace(",", ".")


def read_int(form, field, label, minimum=0):
    """Membaca angka dari form dan memberi pesan validasi yang konsisten."""
    try:
        value = int(form.get(field, ""))
        if value < minimum:
            raise ValueError
        return value
    except (TypeError, ValueError):
        raise ValueError(f"{label} harus berupa angka minimal {minimum}.")


def transaction_filters():
    """Membuat klausa filter riwayat transaksi dengan parameter SQL."""
    code = request.args.get("kode", "").strip()
    start = request.args.get("mulai", "").strip()
    end = request.args.get("sampai", "").strip()
    clauses, params = [], []

    if code:
        clauses.append("kode_transaksi LIKE ?")
        params.append(f"%{code}%")
    if start:
        clauses.append("date(tanggal_transaksi) >= ?")
        params.append(start)
    if end:
        clauses.append("date(tanggal_transaksi) <= ?")
        params.append(end)

    return code, start, end, clauses, params


@app.route("/")
def dashboard():
    db = get_db_connection()
    # Ringkasan inventaris dan pendapatan hari ini.
    stats = db.execute(
        "SELECT COUNT(*) AS total_produk, COALESCE(SUM(stok), 0) AS total_stok FROM produk"
    ).fetchone()
    today = datetime.now().strftime("%Y-%m-%d")
    today_stats = db.execute(
        """SELECT COUNT(*) AS jumlah, COALESCE(SUM(total_harga), 0) AS pendapatan
           FROM transaksi WHERE date(tanggal_transaksi) = ?""",
        (today,),
    ).fetchone()
    low_stock = db.execute(
        """SELECT p.*, k.nama_kategori
           FROM produk p INNER JOIN kategori k ON k.id = p.kategori_id
           WHERE p.stok <= 5 ORDER BY p.stok ASC, p.nama_produk ASC"""
    ).fetchall()
    latest = db.execute(
        "SELECT * FROM transaksi ORDER BY tanggal_transaksi DESC, id DESC LIMIT 5"
    ).fetchall()

    # Pengembangan 2: agregasi jumlah terjual untuk lima produk terlaris.
    # LEFT JOIN memastikan produk yang belum pernah terjual tetap bernilai nol.
    best_sellers = db.execute(
        """SELECT p.id, p.kode_produk, p.nama_produk,
                  COALESCE(SUM(d.jumlah), 0) AS total_terjual,
                  COALESCE(SUM(d.subtotal), 0) AS total_pendapatan
           FROM produk p
           LEFT JOIN detail_transaksi d ON d.produk_id = p.id
           GROUP BY p.id, p.kode_produk, p.nama_produk
           ORDER BY total_terjual DESC, total_pendapatan DESC, p.nama_produk ASC
           LIMIT 5"""
    ).fetchall()
    db.close()

    return render_template(
        "dashboard.html",
        stats=stats,
        today_stats=today_stats,
        low_stock=low_stock,
        latest=latest,
        best_sellers=best_sellers,
    )


@app.route("/kategori")
def kategori():
    db = get_db_connection()
    rows = db.execute(
        """SELECT k.*, COUNT(p.id) AS jumlah_produk
           FROM kategori k LEFT JOIN produk p ON p.kategori_id = k.id
           GROUP BY k.id ORDER BY k.nama_kategori"""
    ).fetchall()
    db.close()
    return render_template("kategori.html", categories=rows)


@app.post("/kategori/tambah")
def kategori_tambah():
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori wajib diisi.", "danger")
        return redirect(url_for("kategori"))

    db = get_db_connection()
    try:
        db.execute("INSERT INTO kategori (nama_kategori) VALUES (?)", (name,))
        db.commit()
        flash("Kategori berhasil ditambahkan.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Nama kategori sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/edit/<int:category_id>")
def kategori_edit(category_id):
    name = request.form.get("nama_kategori", "").strip()
    if not name:
        flash("Nama kategori tidak boleh kosong.", "danger")
        return redirect(url_for("kategori"))

    db = get_db_connection()
    try:
        cursor = db.execute(
            "UPDATE kategori SET nama_kategori = ? WHERE id = ?", (name, category_id)
        )
        db.commit()
        flash("Kategori berhasil diubah." if cursor.rowcount else "Kategori tidak ditemukan.",
              "success" if cursor.rowcount else "danger")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Nama kategori sudah digunakan.", "danger")
    finally:
        db.close()
    return redirect(url_for("kategori"))


@app.post("/kategori/hapus/<int:category_id>")
def kategori_hapus(category_id):
    db = get_db_connection()
    used = db.execute(
        "SELECT COUNT(*) AS jumlah FROM produk WHERE kategori_id = ?", (category_id,)
    ).fetchone()["jumlah"]
    if used:
        flash("Kategori tidak dapat dihapus karena masih digunakan produk.", "danger")
    else:
        cursor = db.execute("DELETE FROM kategori WHERE id = ?", (category_id,))
        db.commit()
        flash("Kategori berhasil dihapus." if cursor.rowcount else "Kategori tidak ditemukan.",
              "success" if cursor.rowcount else "danger")
    db.close()
    return redirect(url_for("kategori"))


def product_form(product=None, form_data=None):
    db = get_db_connection()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall()
    db.close()
    return render_template(
        "produk_form.html", product=product, categories=categories, form_data=form_data or {}
    )


@app.route("/produk")
def produk():
    keyword = request.args.get("q", "").strip()
    category = request.args.get("kategori", "")
    low = request.args.get("stok_rendah", "")
    sort = request.args.get("sort", "nama")
    min_raw = request.args.get("harga_min", "").strip()
    max_raw = request.args.get("harga_maks", "").strip()

    allowed_sorts = {
        "nama": "p.nama_produk ASC",
        "harga_asc": "p.harga ASC, p.nama_produk ASC",
        "harga_desc": "p.harga DESC, p.nama_produk ASC",
        "stok": "p.stok ASC, p.nama_produk ASC",
    }
    clauses, params = [], []
    price_error = ""
    min_price = max_price = None

    # Pengembangan 1: filter harga minimum dan maksimum memakai parameterized query.
    try:
        if min_raw:
            min_price = int(min_raw)
            if min_price < 0:
                raise ValueError
        if max_raw:
            max_price = int(max_raw)
            if max_price < 0:
                raise ValueError
        if min_price is not None and max_price is not None and min_price > max_price:
            price_error = "Harga minimum tidak boleh lebih besar dari harga maksimum."
    except ValueError:
        price_error = "Rentang harga harus diisi dengan bilangan Rupiah nol atau lebih."

    if keyword:
        clauses.append("(p.kode_produk LIKE ? OR p.nama_produk LIKE ?)")
        params.extend([f"%{keyword}%", f"%{keyword}%"])
    if category.isdigit():
        clauses.append("p.kategori_id = ?")
        params.append(int(category))
    if low:
        clauses.append("p.stok <= 5")
    if not price_error:
        if min_price is not None:
            clauses.append("p.harga >= ?")
            params.append(min_price)
        if max_price is not None:
            clauses.append("p.harga <= ?")
            params.append(max_price)

    sql = "SELECT p.*, k.nama_kategori FROM produk p INNER JOIN kategori k ON p.kategori_id = k.id"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if price_error:
        sql += " WHERE 1 = 0" if not clauses else " AND 1 = 0"
    sql += " ORDER BY " + allowed_sorts.get(sort, allowed_sorts["nama"])

    db = get_db_connection()
    products = db.execute(sql, params).fetchall()
    categories = db.execute("SELECT * FROM kategori ORDER BY nama_kategori").fetchall()
    db.close()
    return render_template(
        "produk.html",
        products=products,
        categories=categories,
        q=keyword,
        selected_category=category,
        low=low,
        sort=sort,
        harga_min=min_raw,
        harga_maks=max_raw,
        price_error=price_error,
    )


@app.route("/produk/tambah", methods=["GET", "POST"])
def produk_tambah():
    if request.method == "GET":
        return product_form()

    form_data = request.form.to_dict()
    db = None
    try:
        code = request.form.get("kode_produk", "").strip()
        name = request.form.get("nama_produk", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga")
        stock = read_int(request.form, "stok", "Stok")
        if not code or not name:
            raise ValueError("Kode dan nama produk wajib diisi.")

        db = get_db_connection()
        db.execute(
            """INSERT INTO produk (kode_produk, nama_produk, kategori_id, harga, stok)
               VALUES (?, ?, ?, ?, ?)""",
            (code, name, category, price, stock),
        )
        db.commit()
        flash("Produk berhasil ditambahkan.", "success")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        if db is not None:
            db.rollback()
        if isinstance(error, sqlite3.IntegrityError):
            message = "Kode produk sudah digunakan atau kategori tidak valid."
        else:
            message = str(error)
        flash("Gagal menambah produk: " + message, "danger")
        return product_form(form_data=form_data)
    finally:
        if db is not None:
            db.close()


@app.route("/produk/edit/<int:product_id>", methods=["GET", "POST"])
def produk_edit(product_id):
    db = get_db_connection()
    product = db.execute("SELECT * FROM produk WHERE id = ?", (product_id,)).fetchone()
    db.close()
    if not product:
        flash("Produk tidak ditemukan.", "danger")
        return redirect(url_for("produk"))
    if request.method == "GET":
        return product_form(product)

    form_data = request.form.to_dict()
    db = None
    try:
        name = request.form.get("nama_produk", "").strip()
        category = read_int(request.form, "kategori_id", "Kategori", 1)
        price = read_int(request.form, "harga", "Harga")
        stock = read_int(request.form, "stok", "Stok")
        if not name:
            raise ValueError("Nama produk wajib diisi.")

        db = get_db_connection()
        cursor = db.execute(
            """UPDATE produk SET nama_produk = ?, kategori_id = ?, harga = ?, stok = ?
               WHERE id = ?""",
            (name, category, price, stock, product_id),
        )
        db.commit()
        flash("Produk berhasil diubah." if cursor.rowcount else "Produk tidak ditemukan.",
              "success" if cursor.rowcount else "danger")
        return redirect(url_for("produk"))
    except (ValueError, sqlite3.IntegrityError) as error:
        if db is not None:
            db.rollback()
        flash("Gagal mengubah produk: " + str(error), "danger")
        return product_form(product, form_data)
    finally:
        if db is not None:
            db.close()


@app.post("/produk/hapus/<int:product_id>")
def produk_hapus(product_id):
    db = get_db_connection()
    try:
        cursor = db.execute("DELETE FROM produk WHERE id = ?", (product_id,))
        db.commit()
        if cursor.rowcount:
            flash("Produk berhasil dihapus.", "success")
        else:
            flash("Produk tidak ditemukan.", "danger")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Produk tidak dapat dihapus karena memiliki riwayat transaksi.", "danger")
    finally:
        db.close()
    return redirect(url_for("produk"))


@app.route("/kasir")
def kasir():
    db = get_db_connection()
    products = db.execute(
        "SELECT * FROM produk WHERE stok > 0 ORDER BY nama_produk ASC"
    ).fetchall()
    db.close()
    return render_template("kasir.html", products=products)


@app.post("/kasir/checkout")
def checkout():
    db = None
    try:
        raw_items = request.form.get("items", "")
        payment = read_int(request.form, "jumlah_bayar", "Jumlah bayar")
        requested = {}

        # Format keranjang: id_produk:jumlah,id_produk:jumlah.
        for part in raw_items.split(","):
            if not part:
                continue
            pieces = part.split(":")
            if len(pieces) != 2:
                raise ValueError("Format keranjang tidak valid.")
            product_id, quantity = int(pieces[0]), int(pieces[1])
            requested[product_id] = requested.get(product_id, 0) + quantity

        if not requested:
            raise ValueError("Keranjang masih kosong.")
        if any(product_id <= 0 or quantity <= 0 for product_id, quantity in requested.items()):
            raise ValueError("Jumlah pembelian tidak valid.")

        db = get_db_connection()
        # BEGIN IMMEDIATE mengunci penulisan sejak awal agar stok divalidasi konsisten.
        db.execute("BEGIN IMMEDIATE")
        verified = []
        for product_id, quantity in requested.items():
            product = db.execute(
                "SELECT * FROM produk WHERE id = ?", (product_id,)
            ).fetchone()
            if not product:
                raise ValueError("Produk tidak tersedia.")
            if product["stok"] < quantity:
                raise ValueError(f"Stok {product['nama_produk']} tidak mencukupi.")
            verified.append((product, quantity))

        total = sum(product["harga"] * quantity for product, quantity in verified)
        if payment < total:
            raise ValueError("Uang pembayaran kurang dari total transaksi.")

        transaction_code = "TRX-" + datetime.now().strftime("%Y%m%d%H%M%S%f")
        cursor = db.execute(
            """INSERT INTO transaksi
               (kode_transaksi, tanggal_transaksi, total_harga, jumlah_bayar, kembalian)
               VALUES (?, ?, ?, ?, ?)""",
            (
                transaction_code,
                datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                total,
                payment,
                payment - total,
            ),
        )
        transaction_id = cursor.lastrowid

        for product, quantity in verified:
            # Simpan snapshot nama dan harga untuk menjaga riwayat transaksi.
            db.execute(
                """INSERT INTO detail_transaksi
                   (transaksi_id, produk_id, nama_produk, harga_satuan, jumlah, subtotal)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    transaction_id,
                    product["id"],
                    product["nama_produk"],
                    product["harga"],
                    quantity,
                    product["harga"] * quantity,
                ),
            )
            # Kondisi stok >= jumlah menjadi pengaman tambahan di tingkat query.
            updated = db.execute(
                "UPDATE produk SET stok = stok - ? WHERE id = ? AND stok >= ?",
                (quantity, product["id"], quantity),
            )
            if updated.rowcount != 1:
                raise ValueError("Stok berubah dan tidak mencukupi.")

        db.commit()
        db.close()
        flash("Transaksi berhasil disimpan.", "success")
        return redirect(url_for("transaksi_detail", transaction_id=transaction_id))
    except (ValueError, sqlite3.Error) as error:
        if db is not None:
            db.rollback()
            db.close()
        flash("Transaksi gagal: " + str(error), "danger")
        return redirect(url_for("kasir"))


@app.route("/transaksi")
def transaksi():
    code, start, end, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY tanggal_transaksi DESC, id DESC"
    db = get_db_connection()
    rows = db.execute(sql, params).fetchall()
    db.close()
    return render_template(
        "transaksi.html", transactions=rows, code=code, start=start, end=end
    )


@app.route("/transaksi/<int:transaction_id>")
def transaksi_detail(transaction_id):
    db = get_db_connection()
    transaction = db.execute(
        "SELECT * FROM transaksi WHERE id = ?", (transaction_id,)
    ).fetchone()
    details = db.execute(
        """SELECT d.*, p.kode_produk
           FROM detail_transaksi d INNER JOIN produk p ON p.id = d.produk_id
           WHERE d.transaksi_id = ?""",
        (transaction_id,),
    ).fetchall()
    db.close()
    if not transaction:
        flash("Transaksi tidak ditemukan.", "danger")
        return redirect(url_for("transaksi"))
    return render_template(
        "transaksi_detail.html", transaction=transaction, details=details
    )


def style_worksheet(sheet, currency_columns=(), total_rows=()):
    """Memberi format konsisten pada setiap worksheet laporan."""
    header_fill = PatternFill("solid", fgColor="173B63")
    thin = Side(style="thin", color="D8E1EA")
    sheet.freeze_panes = "A2"
    if sheet.max_row >= 1 and sheet.max_column >= 1:
        sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
        cell.border = Border(bottom=thin)
    for column in sheet.columns:
        values = [len(str(cell.value or "")) for cell in column]
        width = min(max(max(values, default=10) + 3, 12), 34)
        sheet.column_dimensions[get_column_letter(column[0].column)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.border = Border(bottom=thin)
    for column_index in currency_columns:
        for row in sheet.iter_rows(min_row=2, min_col=column_index, max_col=column_index):
            row[0].number_format = '"Rp" #,##0'
    for row_number in total_rows:
        for cell in sheet[row_number]:
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="EAF2F8")


def make_excel(rows, details, product_summary):
    """Membuat workbook tiga sheet: transaksi, rincian, dan rekap per produk."""
    workbook = Workbook()
    summary_sheet = workbook.active
    summary_sheet.title = "Ringkasan Transaksi"
    detail_sheet = workbook.create_sheet("Detail Penjualan")
    product_sheet = workbook.create_sheet("Rekap per Produk")

    summary_sheet.append(
        ["No.", "Kode Transaksi", "Tanggal", "Total Harga", "Jumlah Bayar", "Kembalian"]
    )
    for number, row in enumerate(rows, 1):
        summary_sheet.append(
            [number, row["kode_transaksi"], row["tanggal_transaksi"],
             row["total_harga"], row["jumlah_bayar"], row["kembalian"]]
        )

    detail_sheet.append(
        ["Kode Transaksi", "Tanggal", "Nama Produk", "Harga Satuan", "Jumlah", "Subtotal"]
    )
    for row in details:
        detail_sheet.append(list(row))

    # Pengembangan 3: rekap kuantitas dan pendapatan dikelompokkan per produk.
    product_sheet.append(["No.", "Nama Produk", "Total Terjual", "Total Pendapatan"])
    for number, row in enumerate(product_summary, 1):
        product_sheet.append(
            [number, row["nama_produk"], row["total_terjual"], row["total_pendapatan"]]
        )

    style_worksheet(summary_sheet, currency_columns=(4, 5, 6))
    style_worksheet(detail_sheet, currency_columns=(4, 6))
    style_worksheet(product_sheet, currency_columns=(4,))

    summary_total_row = summary_sheet.max_row + 2
    summary_sheet.cell(summary_total_row, 3, "Total pendapatan")
    summary_sheet.cell(
        summary_total_row, 4,
        f"=SUM(D2:D{summary_sheet.max_row})" if summary_sheet.max_row >= 2 else "=0",
    )
    summary_sheet.cell(summary_total_row, 4).number_format = '"Rp" #,##0'
    style_worksheet(summary_sheet, currency_columns=(4, 5, 6), total_rows=(summary_total_row,))

    product_total_row = product_sheet.max_row + 2
    product_sheet.cell(product_total_row, 2, "Total")
    product_sheet.cell(
        product_total_row, 3,
        f"=SUM(C2:C{product_sheet.max_row})" if product_sheet.max_row >= 2 else "=0",
    )
    product_sheet.cell(
        product_total_row, 4,
        f"=SUM(D2:D{product_sheet.max_row})" if product_sheet.max_row >= 2 else "=0",
    )
    product_sheet.cell(product_total_row, 4).number_format = '"Rp" #,##0'
    style_worksheet(product_sheet, currency_columns=(4,), total_rows=(product_total_row,))

    filename = "laporan_penjualan_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".xlsx"
    workbook.save(EXPORT_DIR / filename)
    return filename


@app.route("/transaksi/export")
def export_excel():
    code, start, end, clauses, params = transaction_filters()
    sql = "SELECT * FROM transaksi"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY tanggal_transaksi DESC, id DESC"

    db = get_db_connection()
    rows = db.execute(sql, params).fetchall()
    transaction_ids = [row["id"] for row in rows]
    details, product_summary = [], []

    if transaction_ids:
        placeholders = ",".join("?" for _ in transaction_ids)
        # IN hanya berisi placeholder; nilai ID tetap dikirim sebagai parameter.
        details = db.execute(
            f"""SELECT t.kode_transaksi, t.tanggal_transaksi, d.nama_produk,
                      d.harga_satuan, d.jumlah, d.subtotal
               FROM detail_transaksi d
               INNER JOIN transaksi t ON t.id = d.transaksi_id
               WHERE t.id IN ({placeholders})
               ORDER BY t.tanggal_transaksi DESC, t.id DESC""",
            transaction_ids,
        ).fetchall()
        product_summary = db.execute(
            f"""SELECT d.nama_produk,
                      SUM(d.jumlah) AS total_terjual,
                      SUM(d.subtotal) AS total_pendapatan
               FROM detail_transaksi d
               INNER JOIN transaksi t ON t.id = d.transaksi_id
               WHERE t.id IN ({placeholders})
               GROUP BY d.produk_id, d.nama_produk
               ORDER BY total_terjual DESC, total_pendapatan DESC, d.nama_produk ASC""",
            transaction_ids,
        ).fetchall()

    db.close()
    filename = make_excel(rows, details, product_summary)
    return send_from_directory(EXPORT_DIR, filename, as_attachment=True)


@app.route("/backup")
def backup():
    backup_files = sorted(
        [path for path in BACKUP_DIR.iterdir() if path.is_file() and path.suffix == ".db"],
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    files = [
        {
            "name": path.name,
            "created_at": datetime.fromtimestamp(path.stat().st_mtime).strftime("%d-%m-%Y %H:%M:%S"),
            "size_kb": round(path.stat().st_size / 1024, 1),
        }
        for path in backup_files
    ]
    return render_template("backup.html", files=files)


@app.post("/backup/create")
def backup_create():
    filename = "smartpos_backup_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".db"
    target = BACKUP_DIR / filename
    source = get_db_connection()
    destination = sqlite3.connect(target)
    try:
        # API backup() membuat salinan konsisten tanpa menyalin file DB aktif mentah.
        source.backup(destination)
        flash("Backup database berhasil dibuat.", "success")
    except sqlite3.Error as error:
        target.unlink(missing_ok=True)
        flash("Backup gagal: " + str(error), "danger")
    finally:
        destination.close()
        source.close()
    return redirect(url_for("backup"))


@app.get("/backup/download/<path:filename>")
def backup_download(filename):
    if Path(filename).name != filename or not filename.endswith(".db"):
        return "Nama file tidak valid", 400
    return send_from_directory(BACKUP_DIR, filename, as_attachment=True)


if __name__ == "__main__":
    app.run(debug=False, host="127.0.0.1", port=5000)
