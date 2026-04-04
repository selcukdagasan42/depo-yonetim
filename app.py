import os
import psycopg2
from psycopg2.extras import RealDictCursor
from flask import Flask, request, jsonify, render_template_string, send_file, session, redirect, url_for
from datetime import datetime, timedelta
from functools import wraps
import io
from openpyxl import Workbook

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gizli-anahtar-degistir')

ADMIN_PASSWORD = '1515'

# Neon PostgreSQL bağlantı URL'si (ortam değişkeninden al)
DATABASE_URL = os.environ.get('DATABASE_URL')
if not DATABASE_URL:
    raise Exception("DATABASE_URL ortam değişkeni ayarlanmamış! Lütfen Neon bağlantı adresinizi DATABASE_URL olarak ekleyin.")

def get_db_connection():
    return psycopg2.connect(DATABASE_URL)

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            brand TEXT NOT NULL,
            selling_price REAL NOT NULL,
            stock INTEGER DEFAULT 0
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS sales (
            id SERIAL PRIMARY KEY,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            selling_price REAL NOT NULL,
            sale_date TEXT NOT NULL,
            canceled INTEGER DEFAULT 0
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS invoices (
            id SERIAL PRIMARY KEY,
            invoice_no TEXT NOT NULL UNIQUE,
            full_name TEXT NOT NULL,
            tc_no TEXT NOT NULL,
            tax_no TEXT,
            date TEXT NOT NULL,
            city TEXT NOT NULL,
            district TEXT NOT NULL,
            payment_type TEXT NOT NULL,
            bank_name TEXT,
            total_amount REAL NOT NULL,
            created_at TEXT NOT NULL
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS invoice_items (
            id SERIAL PRIMARY KEY,
            invoice_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            total_price REAL NOT NULL
        )
    ''')
    # Eski tablolarda full_name yoksa ekle (güvenlik)
    try:
        c.execute("ALTER TABLE invoices ADD COLUMN IF NOT EXISTS full_name TEXT")
    except:
        pass
    conn.commit()
    conn.close()

init_db()

# -------------------- LOGIN SAYFASI --------------------
LOGIN_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <title>Giriş - Depo Yönetim</title>
    <style>
        body { background: #f1f5f9; display: flex; justify-content: center; align-items: center; height: 100vh; font-family: system-ui; }
        .login-card { background: white; padding: 40px; border-radius: 24px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); width: 300px; }
        input { width: 100%; padding: 12px; margin: 10px 0; border-radius: 8px; border: 1px solid #cbd5e1; }
        button { width: 100%; padding: 12px; background: #3b82f6; color: white; border: none; border-radius: 8px; cursor: pointer; }
        h2 { margin-top: 0; }
    </style>
</head>
<body>
    <div class="login-card">
        <h2>🔐 Yönetici Girişi</h2>
        <form method="post">
            <input type="password" name="password" placeholder="Şifre" required>
            <button type="submit">Giriş Yap</button>
        </form>
        {% if error %}
            <p style="color:red;">{{ error }}</p>
        {% endif %}
    </div>
</body>
</html>
'''

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form['password'] == ADMIN_PASSWORD:
            session['logged_in'] = True
            return redirect(url_for('index'))
        else:
            return render_template_string(LOGIN_HTML, error='Hatalı şifre!')
    return render_template_string(LOGIN_HTML, error=None)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

# -------------------- ANA SAYFA HTML (tüm arayüz) --------------------
@app.route('/')
@login_required
def index():
    return render_template_string(MAIN_HTML)

MAIN_HTML = '''
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Depo & Satış & Fatura Yönetimi</title>
    <style>
        * { box-sizing: border-box; font-family: system-ui, sans-serif; }
        body { background: #f1f5f9; margin: 0; padding: 20px; }
        .container { max-width: 1400px; margin: auto; }
        .card { background: white; border-radius: 20px; padding: 24px; margin-bottom: 24px; box-shadow: 0 2px 8px rgba(0,0,0,0.05); }
        h1, h2, h3 { color: #0f172a; margin-top: 0; }
        .tabs { display: flex; gap: 8px; margin-bottom: 24px; border-bottom: 2px solid #e2e8f0; flex-wrap: wrap; }
        .tab-btn { background: none; border: none; padding: 12px 24px; font-size: 1.1rem; cursor: pointer; color: #64748b; font-weight: 600; }
        .tab-btn.active { color: #3b82f6; border-bottom: 2px solid #3b82f6; margin-bottom: -2px; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
        .form-row { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; margin-bottom: 12px; }
        .form-group { display: flex; flex-direction: column; gap: 4px; flex: 1; min-width: 120px; }
        .form-group label { font-size: 0.8rem; font-weight: 600; color: #475569; }
        input, select, button { padding: 10px 16px; border-radius: 10px; border: 1px solid #cbd5e1; font-size: 1rem; }
        button { background: #3b82f6; color: white; border: none; cursor: pointer; font-weight: 600; }
        button:hover { background: #2563eb; }
        .btn-danger { background: #ef4444; }
        .btn-danger:hover { background: #dc2626; }
        .btn-success { background: #10b981; }
        .btn-success:hover { background: #059669; }
        .btn-warning { background: #f59e0b; }
        .btn-warning:hover { background: #d97706; }
        .btn-excel { background: #10b981; }
        table { width: 100%; border-collapse: collapse; overflow-x: auto; display: block; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid #e2e8f0; }
        th { background: #f8fafc; }
        .actions { display: flex; gap: 8px; flex-wrap: wrap; }
        .stock-warning { color: #ef4444; font-weight: bold; }
        .modal { display: none; position: fixed; top:0; left:0; width:100%; height:100%; background: rgba(0,0,0,0.5); justify-content: center; align-items: center; }
        .modal-content { background: white; padding: 30px; border-radius: 24px; width: 90%; max-width: 600px; }
        .close { float: right; font-size: 28px; cursor: pointer; }
        .report-box { background: #f8fafc; padding: 16px; border-radius: 12px; margin-bottom: 20px; }
        .report-stats { display: flex; gap: 20px; flex-wrap: wrap; }
        .stat-card { background: white; padding: 12px 20px; border-radius: 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
        .filter-bar { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; align-items: flex-end; }
        .search-box { margin-bottom: 16px; }
        .search-box input { width: 100%; max-width: 300px; }
        .invoice-items-table { width: 100%; border-collapse: collapse; }
        .invoice-items-table th, .invoice-items-table td { padding: 8px; border-bottom: 1px solid #cbd5e1; background: white; }
        .btn-sm { padding: 4px 8px; font-size: 0.8rem; }
        @media (max-width:700px){ th,td { font-size: 0.8rem; padding: 8px; } }
    </style>
</head>
<body>
<div class="container">
    <div style="display: flex; justify-content: space-between; align-items: center;">
        <h1>📦 Depo & Satış & Fatura Yönetimi</h1>
        <a href="/logout" style="background:#ef4444; padding:8px 16px; color:white; text-decoration:none; border-radius:10px;">Çıkış</a>
    </div>

    <div class="tabs">
        <button class="tab-btn active" data-tab="sales">💰 Satış İşlemleri</button>
        <button class="tab-btn" data-tab="depot">📋 Depo Yönetimi</button>
        <button class="tab-btn" data-tab="invoices">🧾 Faturalar</button>
        <button class="tab-btn" data-tab="reports">📊 Raporlar</button>
    </div>

    <!-- SATIŞ SEKMESİ -->
    <div id="sales-tab" class="tab-content active">
        <div class="card">
            <h2>🛒 Yeni Satış</h2>
            <div class="search-box">
                <input type="text" id="productSearch" placeholder="Ürün adı veya marka ile ara..." autocomplete="off">
            </div>
            <form id="saleForm">
                <div class="form-group">
                    <label>Ürün</label>
                    <select id="productSelect" required size="5" style="height: auto;">
                        <option value="">-- Ürün Seçin --</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Adet</label>
                    <input type="number" id="quantity" step="1" min="1" placeholder="Adet" required>
                </div>
                <div class="form-group">
                    <label>Satış Fiyatı (TL)</label>
                    <input type="number" id="salePrice" step="0.01" placeholder="Otomatik gelir" required>
                </div>
                <button type="submit" class="btn-success">💸 Satış Yap</button>
            </form>
            <div id="saleMessage" style="margin-top: 10px;"></div>
        </div>

        <div class="card">
            <h2>📜 Satış Geçmişi</h2>
            <div class="filter-bar">
                <div class="form-group">
                    <label>Gün Filtresi</label>
                    <select id="dayFilter">
                        <option value="today">Bugün</option>
                        <option value="week">Bu Hafta</option>
                        <option value="all">Tümü</option>
                        <option value="custom">Özel Tarih</option>
                    </select>
                </div>
                <div class="form-group" id="customDateDiv" style="display:none;">
                    <label>Tarih Seç</label>
                    <input type="date" id="customDate">
                </div>
                <button id="applyFilterBtn" class="refresh-btn">Filtrele</button>
                <button id="exportSalesExcelBtn" class="btn-excel">📎 Satışları Excel İndir</button>
            </div>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün</th><th>Adet</th><th>Birim Fiyat</th><th>Toplam Fiyat</th><th>Tarih</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="salesList"><tr><td colspan="7">Yükleniyor...</td>?</tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- DEPO SEKMESİ -->
    <div id="depot-tab" class="tab-content">
        <div class="card">
            <h2>📦 Ürün Ekle / Düzenle</h2>
            <form id="productForm">
                <div class="form-group">
                    <label>Ürün Adı</label>
                    <input type="text" id="name" placeholder="Ürün Adı" required>
                </div>
                <div class="form-group">
                    <label>Marka</label>
                    <input type="text" id="brand" placeholder="Marka" required>
                </div>
                <div class="form-group">
                    <label>Satış Fiyatı (TL)</label>
                    <input type="number" id="sellingPrice" step="0.01" placeholder="Satış Fiyatı" required>
                </div>
                <div class="form-group">
                    <label>Stok</label>
                    <input type="number" id="stock" step="1" placeholder="Stok">
                </div>
                <button type="submit">➕ Ürün Ekle/Güncelle</button>
            </form>
        </div>

        <div class="card">
            <h2>📋 Ürün Listesi (Stok Uyarısı: < 20)</h2>
            <div class="search-box">
                <input type="text" id="productListSearch" placeholder="Ürün adı veya marka ile ara...">
            </div>
            <button class="refresh-btn" id="refreshProductsBtn">🔄 Yenile</button>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün Adı</th><th>Marka</th><th>Satış Fiyatı</th><th>Stok</th><th>İşlemler</th></tr>
                    </thead>
                    <tbody id="productList"><tr><td colspan="6">Yükleniyor...</td>?</tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- FATURA SEKMESİ -->
    <div id="invoices-tab" class="tab-content">
        <div class="card">
            <h2>🧾 Yeni Fatura Kes</h2>
            <form id="invoiceForm">
                <div class="form-row">
                    <div class="form-group">
                        <label>Fatura No</label>
                        <input type="text" id="invoiceNo" placeholder="Otomatik" readonly style="background:#f1f5f9;">
                    </div>
                    <div class="form-group">
                        <label>Ad Soyad</label>
                        <input type="text" id="fullName" placeholder="Ad Soyad" required>
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>TC Kimlik No</label>
                        <input type="text" id="tcNo" placeholder="TC Kimlik No" required>
                    </div>
                    <div class="form-group">
                        <label>Vergi Sicil No</label>
                        <input type="text" id="taxNo" placeholder="Vergi Sicil No">
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>Tarih</label>
                        <input type="date" id="invoiceDate" required>
                    </div>
                    <div class="form-group">
                        <label>İl</label>
                        <input type="text" id="city" placeholder="İl" required>
                    </div>
                    <div class="form-group">
                        <label>İlçe</label>
                        <input type="text" id="district" placeholder="İlçe" required>
                    </div>
                </div>
                <div class="form-row">
                    <div class="form-group">
                        <label>Ödeme Şekli</label>
                        <select id="paymentType" required>
                            <option value="">Seçin</option>
                            <option value="Nakit">Nakit</option>
                            <option value="Kart">Kart</option>
                            <option value="Havale">Havale</option>
                        </select>
                    </div>
                    <div class="form-group">
                        <label>Banka Adı</label>
                        <input type="text" id="bankName" placeholder="Banka Adı (varsa)">
                    </div>
                </div>
            </form>
            <h3>Ürünler</h3>
            <div class="search-box">
                <input type="text" id="invoiceProductSearch" placeholder="Ürün adı veya marka ile ara...">
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px;">
                <select id="invoiceProductSelect">
                    <option value="">-- Ürün Seç --</option>
                </select>
                <input type="number" id="invoiceQuantity" placeholder="Adet" min="1" style="width:100px;">
                <button type="button" id="addInvoiceItemBtn" class="btn-success">➕ Ekle</button>
            </div>
            <table class="invoice-items-table">
                <thead>
                    <tr><th>Ürün</th><th>Marka</th><th>Adet</th><th>Birim Fiyat</th><th>Toplam</th><th></th></tr>
                </thead>
                <tbody id="invoiceItemsList"></tbody>
                <tfoot>
                    <tr><td colspan="4"><strong>Genel Toplam:</strong></td><td id="invoiceTotal">0.00 TL</td><td></td></tr>
                </tfoot>
            </table>
            <button type="button" id="saveInvoiceBtn" class="btn-success">💾 Faturayı Kaydet</button>
            <div id="invoiceMessage"></div>
        </div>

        <div class="card">
            <h2>📜 Fatura Listesi</h2>
            <button id="exportInvoicesExcelBtn" class="btn-excel">📎 Faturaları Excel İndir</button>
            <button class="refresh-btn" id="refreshInvoicesBtn">🔄 Yenile</button>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Fatura No</th><th>Ad Soyad</th><th>TC No</th><th>Vergi No</th><th>Tarih</th><th>İl/İlçe</th><th>Ödeme (Banka)</th><th>Toplam</th><th>Ürünler (Adet)</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="invoicesList"><tr><td colspan="11">Yükleniyor...</td></tr></tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- RAPOR SEKMESİ -->
    <div id="reports-tab" class="tab-content">
        <div class="card">
            <h2>📈 Günlük & Haftalık Satış Raporları</h2>
            <div class="report-box">
                <h3>📅 Bugünkü Satışlar</h3>
                <div id="dailyReport" class="report-stats">Yükleniyor...</div>
            </div>
            <div class="report-box">
                <h3>📆 Son 7 Gün Satışları</h3>
                <div id="weeklyReport" class="report-stats">Yükleniyor...</div>
            </div>
            <button class="refresh-btn" id="refreshReportsBtn">🔄 Yenile</button>
        </div>
    </div>
</div>

<!-- Düzenleme Modalı -->
<div id="editModal" class="modal">
    <div class="modal-content">
        <span class="close">&times;</span>
        <h2>✏️ Ürün Düzenle</h2>
        <form id="editForm">
            <input type="hidden" id="editId">
            <div class="form-group">
                <label>Ürün Adı</label>
                <input type="text" id="editName" required>
            </div>
            <div class="form-group">
                <label>Marka</label>
                <input type="text" id="editBrand" required>
            </div>
            <div class="form-group">
                <label>Satış Fiyatı (TL)</label>
                <input type="number" id="editSellingPrice" step="0.01" required>
            </div>
            <div class="form-group">
                <label>Stok</label>
                <input type="number" id="editStock" step="1">
            </div>
            <button type="submit">Kaydet</button>
        </form>
    </div>
</div>

<script>
    const API_PRODUCTS = '/api/products';
    const API_SALES = '/api/sales';
    const API_REPORTS = '/api/reports';
    const API_INVOICES = '/api/invoices';
    let currentProducts = [];
    let currentSales = [];
    let currentInvoices = [];
    let invoiceItems = [];
    let currentFilter = 'today';
    let customDate = '';

    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const tabId = btn.dataset.tab;
            document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
            document.getElementById(`${tabId}-tab`).classList.add('active');
            if (tabId === 'sales') { loadProducts(); loadSales(); }
            if (tabId === 'depot') { loadProducts(); }
            if (tabId === 'invoices') { loadProducts(); loadInvoices(); }
            if (tabId === 'reports') { loadReports(); }
        });
    });

    document.getElementById('productListSearch')?.addEventListener('input', (e) => {
        const term = e.target.value.toLowerCase();
        document.querySelectorAll('#productList tr').forEach(row => {
            row.style.display = row.innerText.toLowerCase().includes(term) ? '' : 'none';
        });
    });

    document.getElementById('productSearch').addEventListener('input', (e) => {
        const term = e.target.value.toLowerCase();
        const options = document.getElementById('productSelect').options;
        for (let opt of options) {
            if (opt.value === '') continue;
            opt.style.display = opt.textContent.toLowerCase().includes(term) ? '' : 'none';
        }
    });

    async function loadProducts() {
        const res = await fetch(API_PRODUCTS);
        currentProducts = await res.json();
        renderProductTable();
        updateProductSelects();
    }

    function renderProductTable() {
        const tbody = document.getElementById('productList');
        if(!currentProducts.length) { tbody.innerHTML='<tr><td colspan="6">Henüz ürün yok</td></tr>'; return; }
        tbody.innerHTML = currentProducts.map(p => {
            const warn = p.stock < 20 ? 'stock-warning' : '';
            return `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${escapeHtml(p.brand)}</td>
                <td>${Number(p.selling_price).toFixed(2)} TL</td>
                <td class="${warn}">${p.stock}</td>
                <td class="actions">
                    <button class="edit-btn" data-id="${p.id}">Düzenle</button>
                    <button class="delete-btn" data-id="${p.id}">Sil</button>
                </td>
            </tr>`;
        }).join('');
        document.querySelectorAll('.edit-btn').forEach(btn => btn.onclick = () => openEdit(parseInt(btn.dataset.id)));
        document.querySelectorAll('.delete-btn').forEach(btn => btn.onclick = () => deleteProduct(parseInt(btn.dataset.id)));
    }

    function updateProductSelects() {
        const select = document.getElementById('productSelect');
        select.innerHTML = '<option value="">-- Ürün Seçin --</option>';
        currentProducts.forEach(p => {
            const option = document.createElement('option');
            option.value = p.id;
            option.textContent = `${p.brand} ${p.name} (Stok:${p.stock}) - ${Number(p.selling_price).toFixed(2)} TL`;
            option.dataset.price = p.selling_price;
            select.appendChild(option);
        });
        const invSelect = document.getElementById('invoiceProductSelect');
        invSelect.innerHTML = '<option value="">-- Ürün Seç --</option>';
        currentProducts.forEach(p => {
            const option = document.createElement('option');
            option.value = p.id;
            option.textContent = `${p.brand} ${p.name} - ${Number(p.selling_price).toFixed(2)} TL`;
            option.dataset.price = p.selling_price;
            invSelect.appendChild(option);
        });
    }

    document.getElementById('productSelect').addEventListener('change', (e) => {
        const selected = e.target.options[e.target.selectedIndex];
        if (selected && selected.dataset.price) {
            document.getElementById('salePrice').value = parseFloat(selected.dataset.price).toFixed(2);
        } else {
            document.getElementById('salePrice').value = '';
        }
    });

    document.getElementById('saleForm').onsubmit = async (e) => {
        e.preventDefault();
        const productId = document.getElementById('productSelect').value;
        const quantity = parseInt(document.getElementById('quantity').value);
        const sellingPrice = parseFloat(document.getElementById('salePrice').value);
        if(!productId || isNaN(quantity) || quantity<=0 || isNaN(sellingPrice)) {
            alert('Eksik veya hatalı bilgi');
            return;
        }
        const res = await fetch(API_SALES, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ product_id: parseInt(productId), quantity, selling_price: sellingPrice })
        });
        const data = await res.json();
        if(res.ok) {
            document.getElementById('saleMessage').innerHTML = '<span style="color:green;">✅ Satış başarılı!</span>';
            document.getElementById('saleForm').reset();
            document.getElementById('salePrice').value = '';
            await loadProducts();
            await loadSales();
            await loadReports();
            setTimeout(() => document.getElementById('saleMessage').innerHTML = '', 3000);
        } else {
            document.getElementById('saleMessage').innerHTML = `<span style="color:red;">❌ Hata: ${data.error}</span>`;
        }
    };

    async function loadSales() {
        const res = await fetch(API_SALES);
        currentSales = await res.json();
        filterSales();
    }

    function filterSales() {
        let filtered = [...currentSales];
        const today = new Date().toISOString().slice(0,10);
        if (currentFilter === 'today') {
            filtered = currentSales.filter(s => s.sale_date.slice(0,10) === today);
        } else if (currentFilter === 'week') {
            const weekAgo = new Date();
            weekAgo.setDate(weekAgo.getDate() - 7);
            const weekAgoStr = weekAgo.toISOString().slice(0,10);
            filtered = currentSales.filter(s => s.sale_date.slice(0,10) >= weekAgoStr);
        } else if (currentFilter === 'custom' && customDate) {
            filtered = currentSales.filter(s => s.sale_date.slice(0,10) === customDate);
        }
        renderSalesTable(filtered);
    }

    function renderSalesTable(sales) {
        const tbody = document.getElementById('salesList');
        if(!sales.length) { tbody.innerHTML='<tr><td colspan="7">Satış yok</td></tr>'; return; }
        tbody.innerHTML = sales.map(s => {
            const total = s.quantity * s.selling_price;
            return `
            <tr>
                <td>${s.id}</td>
                <td>${escapeHtml(s.product_name)}</td>
                <td>${s.quantity}</td>
                <td>${Number(s.selling_price).toFixed(2)} TL</td>
                <td>${total.toFixed(2)} TL</td>
                <td>${s.sale_date}</td>
                <td><button class="cancel-sale-btn btn-warning" data-id="${s.id}">İptal</button></td>
            </tr>`;
        }).join('');
        document.querySelectorAll('.cancel-sale-btn').forEach(btn => btn.onclick = () => cancelSale(parseInt(btn.dataset.id)));
    }

    async function cancelSale(saleId) {
        if(!confirm('Satış iptal edilecek, stok geri eklenecek. Devam?')) return;
        const res = await fetch(`${API_SALES}/${saleId}/cancel`, { method: 'POST' });
        if(res.ok) {
            await loadProducts();
            await loadSales();
            await loadReports();
            alert('Satış iptal edildi.');
        } else {
            alert('İptal başarısız.');
        }
    }

    document.getElementById('productForm').onsubmit = async (e) => {
        e.preventDefault();
        const name = document.getElementById('name').value.trim();
        const brand = document.getElementById('brand').value.trim();
        const selling_price = parseFloat(document.getElementById('sellingPrice').value);
        const stock = parseInt(document.getElementById('stock').value) || 0;
        if(!name || !brand || isNaN(selling_price)) return alert('Ürün adı, marka ve satış fiyatı zorunlu');
        await fetch(API_PRODUCTS, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, brand, selling_price, stock })
        });
        document.getElementById('productForm').reset();
        await loadProducts();
        await loadReports();
    };

    async function deleteProduct(id) {
        if(!confirm('Ürün silinecek. Satış ve fatura kayıtları etkilenmez. Emin misiniz?')) return;
        await fetch(`${API_PRODUCTS}/${id}`, { method: 'DELETE' });
        await loadProducts();
        await loadReports();
    }

    async function openEdit(id) {
        const p = currentProducts.find(p => p.id === id);
        if(!p) return;
        document.getElementById('editId').value = p.id;
        document.getElementById('editName').value = p.name;
        document.getElementById('editBrand').value = p.brand;
        document.getElementById('editSellingPrice').value = p.selling_price;
        document.getElementById('editStock').value = p.stock;
        document.getElementById('editModal').style.display = 'flex';
    }

    document.getElementById('editForm').onsubmit = async (e) => {
        e.preventDefault();
        const id = parseInt(document.getElementById('editId').value);
        const name = document.getElementById('editName').value.trim();
        const brand = document.getElementById('editBrand').value.trim();
        const selling_price = parseFloat(document.getElementById('editSellingPrice').value);
        const stock = parseInt(document.getElementById('editStock').value) || 0;
        if(!name || !brand || isNaN(selling_price)) return alert('Eksik bilgi');
        await fetch(`${API_PRODUCTS}/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, brand, selling_price, stock })
        });
        document.getElementById('editModal').style.display = 'none';
        await loadProducts();
        await loadReports();
    };

    document.getElementById('invoiceDate').valueAsDate = new Date();
    async function generateInvoiceNo() {
        const res = await fetch(API_INVOICES);
        const invoices = await res.json();
        const maxNo = invoices.reduce((max, inv) => {
            const num = parseInt(inv.invoice_no.replace('INV-', '')) || 0;
            return Math.max(max, num);
        }, 0);
        const newNo = `INV-${(maxNo+1).toString().padStart(5,'0')}`;
        document.getElementById('invoiceNo').value = newNo;
    }
    generateInvoiceNo();

    document.getElementById('invoiceProductSearch').addEventListener('input', (e) => {
        const term = e.target.value.toLowerCase();
        const select = document.getElementById('invoiceProductSelect');
        for (let opt of select.options) {
            if (opt.value === '') continue;
            opt.style.display = opt.textContent.toLowerCase().includes(term) ? '' : 'none';
        }
    });

    document.getElementById('addInvoiceItemBtn').addEventListener('click', () => {
        const productId = document.getElementById('invoiceProductSelect').value;
        const quantity = parseInt(document.getElementById('invoiceQuantity').value);
        if (!productId || isNaN(quantity) || quantity <= 0) {
            alert('Ürün ve geçerli adet seçin');
            return;
        }
        const product = currentProducts.find(p => p.id == productId);
        if (!product) return;
        const unitPrice = product.selling_price;
        const total = unitPrice * quantity;
        invoiceItems.push({
            product_id: product.id,
            name: product.name,
            brand: product.brand,
            quantity: quantity,
            unit_price: unitPrice,
            total: total
        });
        renderInvoiceItems();
        document.getElementById('invoiceProductSelect').value = '';
        document.getElementById('invoiceQuantity').value = '';
    });

    function renderInvoiceItems() {
        const tbody = document.getElementById('invoiceItemsList');
        if (!invoiceItems.length) {
            tbody.innerHTML = '<tr><td colspan="6">Henüz ürün eklenmedi</td></tr>';
            document.getElementById('invoiceTotal').innerText = '0.00 TL';
            return;
        }
        tbody.innerHTML = invoiceItems.map((item, idx) => `
            <tr>
                <td>${escapeHtml(item.name)}</td>
                <td>${escapeHtml(item.brand)}</td>
                <td>${item.quantity}</td>
                <td>${item.unit_price.toFixed(2)} TL</td>
                <td>${item.total.toFixed(2)} TL</td>
                <td><button type="button" class="remove-item btn-sm" data-idx="${idx}">Sil</button></td>
            </tr>
        `).join('');
        const total = invoiceItems.reduce((sum, i) => sum + i.total, 0);
        document.getElementById('invoiceTotal').innerText = total.toFixed(2) + ' TL';
        document.querySelectorAll('.remove-item').forEach(btn => {
            btn.addEventListener('click', (e) => {
                const idx = parseInt(btn.dataset.idx);
                invoiceItems.splice(idx, 1);
                renderInvoiceItems();
            });
        });
    }

    document.getElementById('saveInvoiceBtn').addEventListener('click', async () => {
        const invoiceNo = document.getElementById('invoiceNo').value;
        const fullName = document.getElementById('fullName').value.trim();
        const tcNo = document.getElementById('tcNo').value.trim();
        const taxNo = document.getElementById('taxNo').value.trim();
        const date = document.getElementById('invoiceDate').value;
        const city = document.getElementById('city').value.trim();
        const district = document.getElementById('district').value.trim();
        const paymentType = document.getElementById('paymentType').value;
        const bankName = document.getElementById('bankName').value.trim();
        const totalAmount = parseFloat(document.getElementById('invoiceTotal').innerText);

        if (!invoiceNo || !fullName || !tcNo || !date || !city || !district || !paymentType) {
            alert('Lütfen tüm fatura bilgilerini doldurun');
            return;
        }
        if (invoiceItems.length === 0) {
            alert('En az bir ürün ekleyin');
            return;
        }

        const res = await fetch(API_INVOICES, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                invoice_no: invoiceNo,
                full_name: fullName,
                tc_no: tcNo,
                tax_no: taxNo,
                date: date,
                city: city,
                district: district,
                payment_type: paymentType,
                bank_name: bankName || null,
                total_amount: totalAmount,
                items: invoiceItems
            })
        });
        if (res.ok) {
            alert('Fatura başarıyla kaydedildi.');
            invoiceItems = [];
            renderInvoiceItems();
            document.getElementById('invoiceForm').reset();
            document.getElementById('invoiceDate').valueAsDate = new Date();
            document.getElementById('paymentType').value = '';
            document.getElementById('bankName').value = '';
            document.getElementById('taxNo').value = '';
            await generateInvoiceNo();
            await loadInvoices();
        } else {
            const err = await res.json();
            alert('Hata: ' + err.error);
        }
    });

    async function loadInvoices() {
        const res = await fetch(API_INVOICES);
        currentInvoices = await res.json();
        renderInvoicesTable();
    }

    function renderInvoicesTable() {
        const tbody = document.getElementById('invoicesList');
        if(!currentInvoices.length) { tbody.innerHTML='<tr><td colspan="11">Fatura yok</td></tr>'; return; }
        tbody.innerHTML = currentInvoices.map(inv => {
            const paymentDisplay = inv.bank_name ? `${inv.payment_type} (${inv.bank_name})` : inv.payment_type;
            const productsList = inv.items ? inv.items.map(item => `${item.product_name} (${item.quantity})`).join(', ') : '';
            return `
            <tr>
                <td>${inv.id}</td>
                <td>${escapeHtml(inv.invoice_no)}</td>
                <td>${escapeHtml(inv.full_name)}</td>
                <td>${escapeHtml(inv.tc_no)}</td>
                <td>${escapeHtml(inv.tax_no || '')}</td>
                <td>${inv.date}</td>
                <td>${escapeHtml(inv.city)}/${escapeHtml(inv.district)}</td>
                <td>${escapeHtml(paymentDisplay)}</td>
                <td>${Number(inv.total_amount).toFixed(2)} TL</td>
                <td>${escapeHtml(productsList)}</td>
                <td><button class="delete-invoice-btn btn-danger" data-id="${inv.id}">Sil</button></td>
            </tr>`;
        }).join('');
        document.querySelectorAll('.delete-invoice-btn').forEach(btn => {
            btn.onclick = async () => {
                if(confirm('Fatura silinecek. Geri alınamaz. Devam?')) {
                    const id = parseInt(btn.dataset.id);
                    await fetch(`${API_INVOICES}/${id}`, { method: 'DELETE' });
                    loadInvoices();
                }
            };
        });
    }

    async function loadReports() {
        const res = await fetch(API_REPORTS);
        const reports = await res.json();
        const daily = reports.daily;
        const weekly = reports.weekly;
        document.getElementById('dailyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${daily.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${daily.total_revenue.toFixed(2)} TL</div>
        `;
        document.getElementById('weeklyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${weekly.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${weekly.total_revenue.toFixed(2)} TL</div>
        `;
    }

    document.getElementById('exportSalesExcelBtn').addEventListener('click', () => {
        window.location.href = '/export/sales/excel';
    });
    document.getElementById('exportInvoicesExcelBtn').addEventListener('click', () => {
        window.location.href = '/export/invoices/excel';
    });

    document.getElementById('dayFilter').addEventListener('change', (e) => {
        const val = e.target.value;
        if (val === 'custom') {
            document.getElementById('customDateDiv').style.display = 'flex';
        } else {
            document.getElementById('customDateDiv').style.display = 'none';
            currentFilter = val;
            filterSales();
        }
    });
    document.getElementById('applyFilterBtn').addEventListener('click', () => {
        const filterVal = document.getElementById('dayFilter').value;
        if (filterVal === 'custom') {
            customDate = document.getElementById('customDate').value;
            if (!customDate) return alert('Lütfen bir tarih seçin');
            currentFilter = 'custom';
        } else {
            currentFilter = filterVal;
        }
        filterSales();
    });

    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }

    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };
    document.getElementById('refreshProductsBtn').onclick = () => { loadProducts(); loadReports(); };
    document.getElementById('refreshReportsBtn').onclick = loadReports;
    document.getElementById('refreshInvoicesBtn').onclick = loadInvoices;

    loadProducts();
    loadSales();
    loadInvoices();
    loadReports();
</script>
</body>
</html>
'''

# -------------------- API ROUTES (PostgreSQL) --------------------
@app.route('/api/products', methods=['GET'])
@login_required
def get_products():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT id, name, brand, selling_price, stock FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1], 'brand': r[2], 'selling_price': r[3], 'stock': r[4]} for r in rows])

@app.route('/api/products', methods=['POST'])
@login_required
def add_product():
    data = request.json
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('INSERT INTO products (name, brand, selling_price, stock) VALUES (%s, %s, %s, %s)',
              (data['name'], data['brand'], data['selling_price'], data.get('stock', 0)))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['PUT'])
@login_required
def update_product(id):
    data = request.json
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('UPDATE products SET name=%s, brand=%s, selling_price=%s, stock=%s WHERE id=%s',
              (data['name'], data['brand'], data['selling_price'], data['stock'], id))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['DELETE'])
@login_required
def delete_product(id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('DELETE FROM products WHERE id=%s', (id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/sales', methods=['GET'])
@login_required
def get_sales():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        SELECT sales.id, sales.product_id, products.name, sales.quantity, sales.selling_price, sales.sale_date
        FROM sales
        JOIN products ON sales.product_id = products.id
        WHERE sales.canceled = 0
        ORDER BY sales.id DESC
    ''')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'product_id': r[1], 'product_name': r[2], 'quantity': r[3], 'selling_price': r[4], 'sale_date': r[5]} for r in rows])

@app.route('/api/sales', methods=['POST'])
@login_required
def add_sale():
    data = request.json
    product_id = data['product_id']
    quantity = data['quantity']
    selling_price = data['selling_price']
    sale_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT stock FROM products WHERE id=%s', (product_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': 'Ürün bulunamadı'}), 404
    current_stock = row[0]
    if current_stock < quantity:
        conn.close()
        return jsonify({'error': f'Yetersiz stok (Mevcut: {current_stock})'}), 400
    new_stock = current_stock - quantity
    c.execute('UPDATE products SET stock=%s WHERE id=%s', (new_stock, product_id))
    c.execute('INSERT INTO sales (product_id, quantity, selling_price, sale_date, canceled) VALUES (%s,%s,%s,%s,0)',
              (product_id, quantity, selling_price, sale_date))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/sales/<int:sale_id>/cancel', methods=['POST'])
@login_required
def cancel_sale(sale_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT product_id, quantity FROM sales WHERE id=%s AND canceled=0', (sale_id,))
    sale = c.fetchone()
    if not sale:
        conn.close()
        return jsonify({'error': 'Satış bulunamadı veya iptal edilmiş'}), 404
    product_id, quantity = sale
    c.execute('UPDATE products SET stock = stock + %s WHERE id=%s', (quantity, product_id))
    c.execute('UPDATE sales SET canceled=1 WHERE id=%s', (sale_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/reports', methods=['GET'])
@login_required
def get_reports():
    conn = get_db_connection()
    c = conn.cursor()
    today = datetime.now().strftime('%Y-%m-%d')
    week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
    c.execute('''
        SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(quantity * selling_price),0)
        FROM sales
        WHERE DATE(sale_date) = %s AND canceled = 0
    ''', (today,))
    daily = c.fetchone()
    c.execute('''
        SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(quantity * selling_price),0)
        FROM sales
        WHERE DATE(sale_date) >= %s AND canceled = 0
    ''', (week_ago,))
    weekly = c.fetchone()
    conn.close()
    return jsonify({
        'daily': {'total_quantity': daily[0], 'total_revenue': daily[1]},
        'weekly': {'total_quantity': weekly[0], 'total_revenue': weekly[1]}
    })

@app.route('/api/invoices', methods=['GET'])
@login_required
def get_invoices():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT id, invoice_no, full_name, tc_no, tax_no, date, city, district, payment_type, bank_name, total_amount FROM invoices ORDER BY id DESC')
    rows = c.fetchall()
    invoices = []
    for r in rows:
        c.execute('SELECT p.name, ii.quantity FROM invoice_items ii JOIN products p ON ii.product_id = p.id WHERE ii.invoice_id = %s', (r[0],))
        items = c.fetchall()
        invoices.append({
            'id': r[0], 'invoice_no': r[1], 'full_name': r[2], 'tc_no': r[3], 'tax_no': r[4], 'date': r[5],
            'city': r[6], 'district': r[7], 'payment_type': r[8], 'bank_name': r[9], 'total_amount': r[10],
            'items': [{'product_name': i[0], 'quantity': i[1]} for i in items]
        })
    conn.close()
    return jsonify(invoices)

@app.route('/api/invoices/<int:invoice_id>', methods=['GET'])
@login_required
def get_invoice_detail(invoice_id):
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM invoices WHERE id=%s', (invoice_id,))
    inv = c.fetchone()
    if not inv:
        conn.close()
        return jsonify({'error': 'Bulunamadı'}), 404
    c.execute('''
        SELECT ii.*, p.name as product_name, p.brand
        FROM invoice_items ii
        JOIN products p ON ii.product_id = p.id
        WHERE ii.invoice_id = %s
    ''', (invoice_id,))
    items = c.fetchall()
    conn.close()
    return jsonify({
        'invoice': {'id': inv[0], 'invoice_no': inv[1], 'full_name': inv[2], 'tc_no': inv[3], 'tax_no': inv[4], 'date': inv[5], 'city': inv[6], 'district': inv[7], 'payment_type': inv[8], 'bank_name': inv[9], 'total_amount': inv[10]},
        'items': [{'product_name': i[5], 'brand': i[6], 'quantity': i[3], 'unit_price': i[4], 'total_price': i[5]} for i in items]
    })

@app.route('/api/invoices', methods=['POST'])
@login_required
def create_invoice():
    data = request.json
    conn = get_db_connection()
    c = conn.cursor()
    try:
        c.execute('''
            INSERT INTO invoices (invoice_no, full_name, tc_no, tax_no, date, city, district, payment_type, bank_name, total_amount, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        ''', (data['invoice_no'], data['full_name'], data['tc_no'], data.get('tax_no'), data['date'], data['city'], data['district'],
              data['payment_type'], data['bank_name'], data['total_amount'], datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        invoice_id = c.fetchone()[0]
        for item in data['items']:
            c.execute('INSERT INTO invoice_items (invoice_id, product_id, quantity, unit_price, total_price) VALUES (%s,%s,%s,%s,%s)',
                      (invoice_id, item['product_id'], item['quantity'], item['unit_price'], item['total']))
        conn.commit()
        conn.close()
        return jsonify({'status': 'ok', 'invoice_id': invoice_id})
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/api/invoices/<int:invoice_id>', methods=['DELETE'])
@login_required
def delete_invoice(invoice_id):
    conn = get_db_connection()
    c = conn.cursor()
    try:
        c.execute('DELETE FROM invoice_items WHERE invoice_id=%s', (invoice_id,))
        c.execute('DELETE FROM invoices WHERE id=%s', (invoice_id,))
        conn.commit()
        conn.close()
        return jsonify({'status': 'ok'})
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({'error': str(e)}), 500

@app.route('/export/sales/excel', methods=['GET'])
@login_required
def export_sales_excel():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        SELECT sales.id, products.name, sales.quantity, sales.selling_price, (sales.quantity * sales.selling_price), sales.sale_date
        FROM sales
        JOIN products ON sales.product_id = products.id
        WHERE sales.canceled = 0
        ORDER BY sales.id DESC
    ''')
    sales = c.fetchall()
    c.execute('SELECT name, brand, stock, selling_price FROM products ORDER BY name')
    stocks = c.fetchall()
    conn.close()
    wb = Workbook()
    ws_sales = wb.active
    ws_sales.title = "Satışlar"
    ws_sales.append(['Satış ID', 'Ürün Adı', 'Adet', 'Birim Fiyat (TL)', 'Toplam Fiyat (TL)', 'Tarih'])
    for s in sales:
        ws_sales.append(list(s))
    ws_stock = wb.create_sheet("Stok Durumu")
    ws_stock.append(['Ürün Adı', 'Marka', 'Stok', 'Satış Fiyatı (TL)'])
    for st in stocks:
        ws_stock.append(list(st))
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, download_name='satis_ve_stok.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/export/invoices/excel', methods=['GET'])
@login_required
def export_invoices_excel():
    conn = get_db_connection()
    c = conn.cursor()
    c.execute('''
        SELECT i.invoice_no, i.full_name, i.tc_no, i.tax_no, i.date, i.city, i.district, i.payment_type, i.bank_name,
               p.name, p.brand, ii.quantity, ii.unit_price, ii.total_price
        FROM invoice_items ii
        JOIN invoices i ON ii.invoice_id = i.id
        JOIN products p ON ii.product_id = p.id
        ORDER BY i.id DESC, ii.id
    ''')
    rows = c.fetchall()
    conn.close()
    wb = Workbook()
    ws = wb.active
    ws.title = "Faturalar"
    ws.append(['Fatura No', 'Ad Soyad', 'TC No', 'Vergi Sicil No', 'Tarih', 'İl', 'İlçe', 'Ödeme Şekli', 'Banka Adı',
               'Ürün Adı', 'Marka', 'Adet', 'Birim Fiyat (TL)', 'Toplam Tutar (TL)'])
    for row in rows:
        ws.append(list(row))
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, download_name='faturalar_detayli.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
