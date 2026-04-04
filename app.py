import os
import sqlite3
from flask import Flask, request, jsonify, render_template_string, send_file, session, redirect, url_for
from datetime import datetime, timedelta
from functools import wraps
import io
from openpyxl import Workbook

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gizli-anahtar-degistir')

# Şifre 1515
ADMIN_PASSWORD = '1515'

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def init_db():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Ürün tablosu (marka eklendi, kar marjı yok)
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        brand TEXT NOT NULL,
        purchase_price REAL NOT NULL,
        selling_price REAL NOT NULL,
        stock INTEGER DEFAULT 0
    )''')
    # Satış tablosu
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        selling_price REAL NOT NULL,
        sale_date TEXT NOT NULL,
        canceled INTEGER DEFAULT 0
    )''')
    # Fatura tabloları
    c.execute('''CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_no TEXT NOT NULL,
        customer_name TEXT NOT NULL,
        invoice_date TEXT NOT NULL,
        total_amount REAL NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS invoice_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        total REAL NOT NULL
    )''')
    conn.commit()
    conn.close()

init_db()

# Login sayfası (aynı, şifre 1515)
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

@app.route('/')
@login_required
def index():
    return render_template_string(MAIN_HTML)

# Ana HTML (marka filtresi, ürün arama, fatura bölümü)
MAIN_HTML = '''
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Depo & Satış Yönetimi</title>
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
        form { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; }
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
        .modal-content { background: white; padding: 30px; border-radius: 24px; width: 90%; max-width: 500px; }
        .close { float: right; font-size: 28px; cursor: pointer; }
        .report-box { background: #f8fafc; padding: 16px; border-radius: 12px; margin-bottom: 20px; display: inline-block; width: 100%; }
        .report-stats { display: flex; gap: 20px; flex-wrap: wrap; }
        .stat-card { background: white; padding: 12px 20px; border-radius: 12px; box-shadow: 0 1px 2px rgba(0,0,0,0.05); }
        .filter-bar { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; align-items: flex-end; }
        .search-box { position: relative; }
        .search-results { position: absolute; background: white; border: 1px solid #cbd5e1; max-height: 200px; overflow-y: auto; width: 100%; z-index: 1000; }
        .search-results div { padding: 8px; cursor: pointer; }
        .search-results div:hover { background: #f1f5f9; }
    </style>
</head>
<body>
<div class="container">
    <div style="display: flex; justify-content: space-between; align-items: center;">
        <h1>📦 Depo & Satış Yönetimi</h1>
        <a href="/logout" style="background:#ef4444; padding:8px 16px; color:white; text-decoration:none; border-radius:10px;">Çıkış</a>
    </div>

    <div class="tabs">
        <button class="tab-btn active" data-tab="sales">💰 Satış İşlemleri</button>
        <button class="tab-btn" data-tab="depot">📋 Depo Yönetimi</button>
        <button class="tab-btn" data-tab="reports">📊 Raporlar</button>
        <button class="tab-btn" data-tab="invoices">🧾 Faturalar</button>
    </div>

    <!-- SATIŞ SEKMESİ -->
    <div id="sales-tab" class="tab-content active">
        <div class="card">
            <h2>🛒 Yeni Satış</h2>
            <form id="saleForm">
                <div class="form-group search-box">
                    <label>Ürün Ara</label>
                    <input type="text" id="productSearch" placeholder="Ürün adı veya marka yazın" autocomplete="off">
                    <div id="searchResults" class="search-results" style="display:none;"></div>
                    <input type="hidden" id="selectedProductId">
                </div>
                <div class="form-group">
                    <label>Adet</label>
                    <input type="number" id="quantity" step="1" min="1" placeholder="Adet" required>
                </div>
                <div class="form-group">
                    <label>Satış Fiyatı (TL)</label>
                    <input type="number" id="salePrice" step="0.01" placeholder="Satış Fiyatı" required>
                </div>
                <button type="submit" class="btn-success">💸 Satış Yap</button>
            </form>
            <div id="saleMessage" style="margin-top: 10px;"></div>
        </div>

        <div class="card">
            <h2>📜 Satış Geçmişi (Gün Filtresi)</h2>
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
                <button id="exportExcelBtn" class="btn-excel">📎 Excel İndir</button>
            </div>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün</th><th>Adet</th><th>Birim Fiyat</th><th>Toplam</th><th>Tarih</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="salesList"><tr><td colspan="7">Yükleniyor...</td></tr></tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- DEPO SEKMESİ (marka eklendi, kar marjı yok) -->
    <div id="depot-tab" class="tab-content">
        <div class="card">
            <h2>📦 Ürün Ekle / Düzenle</h2>
            <form id="productForm">
                <div class="form-group">
                    <label>Ürün Adı</label>
                    <input type="text" id="name" required>
                </div>
                <div class="form-group">
                    <label>Marka</label>
                    <input type="text" id="brand" required>
                </div>
                <div class="form-group">
                    <label>Giriş Fiyatı (TL)</label>
                    <input type="number" id="purchasePrice" step="0.01" required>
                </div>
                <div class="form-group">
                    <label>Satış Fiyatı (TL)</label>
                    <input type="number" id="sellingPrice" step="0.01" required>
                </div>
                <div class="form-group">
                    <label>Stok</label>
                    <input type="number" id="stock" step="1" value="0">
                </div>
                <button type="submit">➕ Ürün Ekle/Güncelle</button>
            </form>
        </div>

        <div class="card">
            <h2>📋 Ürün Listesi</h2>
            <div class="filter-bar">
                <div class="form-group">
                    <label>Marka Filtresi</label>
                    <select id="brandFilter">
                        <option value="all">Tüm Markalar</option>
                    </select>
                </div>
                <button id="applyBrandFilter" class="refresh-btn">Filtrele</button>
                <button id="refreshProductsBtn" class="refresh-btn">🔄 Yenile</button>
            </div>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün Adı</th><th>Marka</th><th>Giriş Fiyatı</th><th>Satış Fiyatı</th><th>Stok</th><th>İşlemler</th></tr>
                    </thead>
                    <tbody id="productList"><td><td colspan="7">Yükleniyor...</td></tr></tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- RAPOR SEKMESİ -->
    <div id="reports-tab" class="tab-content">
        <div class="card">
            <h2>📈 Günlük & Haftalık Raporlar</h2>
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

    <!-- FATURA SEKMESİ -->
    <div id="invoices-tab" class="tab-content">
        <div class="card">
            <h2>🧾 Yeni Fatura Kes</h2>
            <form id="invoiceForm">
                <div class="form-group">
                    <label>Müşteri Adı</label>
                    <input type="text" id="customerName" required>
                </div>
                <div class="form-group">
                    <label>Fatura Tarihi</label>
                    <input type="date" id="invoiceDate" required>
                </div>
                <h3>Ürünler</h3>
                <div id="invoiceItems">
                    <div class="invoice-item" style="display:flex; gap:8px; margin-bottom:8px;">
                        <select class="invoice-product" style="flex:2;" required>
                            <option value="">Ürün Seç</option>
                        </select>
                        <input type="number" class="invoice-quantity" placeholder="Adet" style="flex:1;" required>
                        <input type="number" class="invoice-price" placeholder="Fiyat" step="0.01" style="flex:1;" required>
                        <button type="button" class="remove-item-btn" style="background:#ef4444;">Sil</button>
                    </div>
                </div>
                <button type="button" id="addItemBtn" class="btn-success" style="margin-top:8px;">+ Ürün Ekle</button>
                <div style="margin-top:16px;">
                    <strong>Toplam Tutar: </strong><span id="invoiceTotal">0.00</span> TL
                </div>
                <button type="submit" style="margin-top:16px;">Fatura Kes</button>
            </form>
        </div>
        <div class="card">
            <h2>📑 Fatura Listesi</h2>
            <button id="refreshInvoicesBtn" class="refresh-btn">🔄 Yenile</button>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>Fatura No</th><th>Müşteri</th><th>Tarih</th><th>Toplam Tutar</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="invoicesList"><tr><td colspan="5">Yükleniyor...</td></tr></tbody>
                </table>
            </div>
        </div>
    </div>
</div>

<!-- Düzenleme Modalı (ürün) -->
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
                <label>Giriş Fiyatı (TL)</label>
                <input type="number" id="editPurchasePrice" step="0.01" required>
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
    let currentFilter = 'today';
    let customDate = '';

    // Sekme geçişleri
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const tabId = btn.dataset.tab;
            document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
            document.getElementById(`${tabId}-tab`).classList.add('active');
            if (tabId === 'sales') { loadProducts(); loadSales(); }
            if (tabId === 'depot') { loadProducts(); loadBrandFilter(); }
            if (tabId === 'reports') { loadReports(); }
            if (tabId === 'invoices') { loadInvoices(); loadProductSelects(); }
        });
    });

    // Ürün arama (satış sekmesi)
    const searchInput = document.getElementById('productSearch');
    const searchResultsDiv = document.getElementById('searchResults');
    let searchTimeout;

    searchInput.addEventListener('input', () => {
        clearTimeout(searchTimeout);
        searchTimeout = setTimeout(() => {
            const term = searchInput.value.toLowerCase();
            if (term.length < 2) {
                searchResultsDiv.style.display = 'none';
                return;
            }
            const filtered = currentProducts.filter(p => p.name.toLowerCase().includes(term) || p.brand.toLowerCase().includes(term));
            if (filtered.length === 0) {
                searchResultsDiv.style.display = 'none';
                return;
            }
            searchResultsDiv.innerHTML = filtered.map(p => `<div data-id="${p.id}" data-price="${p.selling_price}">${p.brand} - ${p.name} (Stok:${p.stock}) - ${p.selling_price} TL</div>`).join('');
            searchResultsDiv.style.display = 'block';
            document.querySelectorAll('#searchResults div').forEach(div => {
                div.addEventListener('click', () => {
                    const id = div.dataset.id;
                    const price = div.dataset.price;
                    const product = currentProducts.find(p => p.id == id);
                    if (product) {
                        searchInput.value = `${product.brand} - ${product.name}`;
                        document.getElementById('selectedProductId').value = id;
                        document.getElementById('salePrice').value = product.selling_price;
                        searchResultsDiv.style.display = 'none';
                    }
                });
            });
        }, 300);
    });
    document.addEventListener('click', (e) => {
        if (!searchInput.contains(e.target) && !searchResultsDiv.contains(e.target)) {
            searchResultsDiv.style.display = 'none';
        }
    });

    // Filtreleme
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
        tbody.innerHTML = sales.map(s => `
            <tr>
                <td>${s.id}</td>
                <td>${escapeHtml(s.product_name)}</td>
                <td>${s.quantity}</td>
                <td>${Number(s.selling_price).toFixed(2)} TL</td>
                <td>${(s.quantity * s.selling_price).toFixed(2)} TL</td>
                <td>${s.sale_date}</td>
                <td><button class="cancel-sale-btn btn-warning" data-id="${s.id}">İptal</button></td>
            </tr>
        `).join('');
        document.querySelectorAll('.cancel-sale-btn').forEach(btn => btn.onclick = () => cancelSale(parseInt(btn.dataset.id)));
    }

    async function loadSales() {
        const res = await fetch(API_SALES);
        currentSales = await res.json();
        filterSales();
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

    async function loadProducts() {
        const res = await fetch(API_PRODUCTS);
        currentProducts = await res.json();
        renderProductTable();
        updateBrandFilter();
        updateInvoiceProductSelects();
    }

    function renderProductTable() {
        const brandFilter = document.getElementById('brandFilter').value;
        let filtered = currentProducts;
        if (brandFilter !== 'all') filtered = currentProducts.filter(p => p.brand === brandFilter);
        const tbody = document.getElementById('productList');
        if(!filtered.length) { tbody.innerHTML='<tr><td colspan="7">Henüz ürün yok</td></tr>'; return; }
        tbody.innerHTML = filtered.map(p => {
            const warn = p.stock < 20 ? 'stock-warning' : '';
            return `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${escapeHtml(p.brand)}</td>
                <td>${Number(p.purchase_price).toFixed(2)} TL</td>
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

    function updateBrandFilter() {
        const brands = [...new Set(currentProducts.map(p => p.brand))];
        const select = document.getElementById('brandFilter');
        select.innerHTML = '<option value="all">Tüm Markalar</option>' + brands.map(b => `<option value="${escapeHtml(b)}">${escapeHtml(b)}</option>`).join('');
    }
    document.getElementById('applyBrandFilter').addEventListener('click', () => renderProductTable());
    document.getElementById('refreshProductsBtn').addEventListener('click', () => loadProducts());

    // Ürün ekleme (kar marjı yok)
    document.getElementById('productForm').onsubmit = async (e) => {
        e.preventDefault();
        const name = document.getElementById('name').value.trim();
        const brand = document.getElementById('brand').value.trim();
        const purchase_price = parseFloat(document.getElementById('purchasePrice').value);
        const selling_price = parseFloat(document.getElementById('sellingPrice').value);
        const stock = parseInt(document.getElementById('stock').value) || 0;
        if(!name || !brand || isNaN(purchase_price) || isNaN(selling_price)) return alert('Tüm alanları doldurun');
        await fetch(API_PRODUCTS, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, brand, purchase_price, selling_price, stock })
        });
        document.getElementById('productForm').reset();
        await loadProducts();
        await loadReports();
    };

    async function deleteProduct(id) {
        if(!confirm('Ürün silinecek. Emin misiniz?')) return;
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
        document.getElementById('editPurchasePrice').value = p.purchase_price;
        document.getElementById('editSellingPrice').value = p.selling_price;
        document.getElementById('editStock').value = p.stock;
        document.getElementById('editModal').style.display = 'flex';
    }

    document.getElementById('editForm').onsubmit = async (e) => {
        e.preventDefault();
        const id = parseInt(document.getElementById('editId').value);
        const name = document.getElementById('editName').value.trim();
        const brand = document.getElementById('editBrand').value.trim();
        const purchase_price = parseFloat(document.getElementById('editPurchasePrice').value);
        const selling_price = parseFloat(document.getElementById('editSellingPrice').value);
        const stock = parseInt(document.getElementById('editStock').value) || 0;
        await fetch(`${API_PRODUCTS}/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, brand, purchase_price, selling_price, stock })
        });
        document.getElementById('editModal').style.display = 'none';
        await loadProducts();
        await loadReports();
    };

    document.getElementById('saleForm').onsubmit = async (e) => {
        e.preventDefault();
        const productId = document.getElementById('selectedProductId').value;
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
            document.getElementById('selectedProductId').value = '';
            document.getElementById('productSearch').value = '';
            await loadProducts();
            await loadSales();
            await loadReports();
            setTimeout(() => document.getElementById('saleMessage').innerHTML = '', 3000);
        } else {
            document.getElementById('saleMessage').innerHTML = `<span style="color:red;">❌ Hata: ${data.error}</span>`;
        }
    };

    async function loadReports() {
        const res = await fetch(API_REPORTS);
        const reports = await res.json();
        document.getElementById('dailyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${reports.daily.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${reports.daily.total_revenue.toFixed(2)} TL</div>
            <div class="stat-card">📈 Kar: ${reports.daily.total_profit.toFixed(2)} TL</div>
        `;
        document.getElementById('weeklyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${reports.weekly.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${reports.weekly.total_revenue.toFixed(2)} TL</div>
            <div class="stat-card">📈 Kar: ${reports.weekly.total_profit.toFixed(2)} TL</div>
        `;
    }

    // Fatura işlemleri
    async function loadInvoices() {
        const res = await fetch(API_INVOICES);
        const invoices = await res.json();
        const tbody = document.getElementById('invoicesList');
        if(!invoices.length) { tbody.innerHTML='<tr><td colspan="5">Fatura yok</td></tr>'; return; }
        tbody.innerHTML = invoices.map(inv => `
            <tr>
                <td>${inv.invoice_no}</td>
                <td>${escapeHtml(inv.customer_name)}</td>
                <td>${inv.invoice_date}</td>
                <td>${Number(inv.total_amount).toFixed(2)} TL</td>
                <td><button class="view-invoice-btn" data-id="${inv.id}">Görüntüle</button></td>
            </tr>
        `).join('');
        document.querySelectorAll('.view-invoice-btn').forEach(btn => btn.onclick = () => viewInvoice(parseInt(btn.dataset.id)));
    }

    async function loadProductSelects() {
        const res = await fetch(API_PRODUCTS);
        const products = await res.json();
        const selects = document.querySelectorAll('.invoice-product');
        selects.forEach(select => {
            const currentVal = select.value;
            select.innerHTML = '<option value="">Ürün Seç</option>' + products.map(p => `<option value="${p.id}" data-price="${p.selling_price}" data-name="${p.name}">${p.brand} - ${p.name} (${p.selling_price} TL)</option>`).join('');
            if (currentVal) select.value = currentVal;
        });
    }

    function updateInvoiceProductSelects() {
        loadProductSelects();
    }

    function calculateInvoiceTotal() {
        let total = 0;
        document.querySelectorAll('.invoice-item').forEach(item => {
            const qty = parseFloat(item.querySelector('.invoice-quantity').value) || 0;
            const price = parseFloat(item.querySelector('.invoice-price').value) || 0;
            total += qty * price;
        });
        document.getElementById('invoiceTotal').innerText = total.toFixed(2);
    }

    document.getElementById('addItemBtn').addEventListener('click', () => {
        const container = document.getElementById('invoiceItems');
        const newItem = document.createElement('div');
        newItem.className = 'invoice-item';
        newItem.style.display = 'flex';
        newItem.style.gap = '8px';
        newItem.style.marginBottom = '8px';
        newItem.innerHTML = `
            <select class="invoice-product" style="flex:2;" required>
                <option value="">Ürün Seç</option>
            </select>
            <input type="number" class="invoice-quantity" placeholder="Adet" style="flex:1;" required>
            <input type="number" class="invoice-price" placeholder="Fiyat" step="0.01" style="flex:1;" required>
            <button type="button" class="remove-item-btn" style="background:#ef4444;">Sil</button>
        `;
        container.appendChild(newItem);
        loadProductSelects();
        newItem.querySelector('.invoice-product').addEventListener('change', (e) => {
            const opt = e.target.options[e.target.selectedIndex];
            if (opt && opt.dataset.price) {
                newItem.querySelector('.invoice-price').value = opt.dataset.price;
                calculateInvoiceTotal();
            }
        });
        newItem.querySelector('.invoice-quantity').addEventListener('input', calculateInvoiceTotal);
        newItem.querySelector('.invoice-price').addEventListener('input', calculateInvoiceTotal);
        newItem.querySelector('.remove-item-btn').addEventListener('click', () => {
            newItem.remove();
            calculateInvoiceTotal();
        });
        calculateInvoiceTotal();
    });

    document.getElementById('invoiceForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        const customerName = document.getElementById('customerName').value.trim();
        const invoiceDate = document.getElementById('invoiceDate').value;
        if (!customerName || !invoiceDate) return alert('Müşteri adı ve tarih girin');
        const items = [];
        let total = 0;
        document.querySelectorAll('.invoice-item').forEach(item => {
            const productSelect = item.querySelector('.invoice-product');
            const productId = productSelect.value;
            const productName = productSelect.options[productSelect.selectedIndex]?.text.split(' - ')[1] || '';
            const quantity = parseFloat(item.querySelector('.invoice-quantity').value) || 0;
            const unitPrice = parseFloat(item.querySelector('.invoice-price').value) || 0;
            if (productId && quantity > 0 && unitPrice > 0) {
                items.push({ product_id: parseInt(productId), product_name: productName, quantity, unit_price: unitPrice, total: quantity * unitPrice });
                total += quantity * unitPrice;
            }
        });
        if (items.length === 0) return alert('En az bir ürün ekleyin');
        const res = await fetch(API_INVOICES, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ customer_name: customerName, invoice_date: invoiceDate, items, total_amount: total })
        });
        if (res.ok) {
            alert('Fatura kesildi');
            document.getElementById('invoiceForm').reset();
            document.getElementById('invoiceItems').innerHTML = `<div class="invoice-item" style="display:flex; gap:8px; margin-bottom:8px;">
                <select class="invoice-product" style="flex:2;" required><option value="">Ürün Seç</option></select>
                <input type="number" class="invoice-quantity" placeholder="Adet" style="flex:1;" required>
                <input type="number" class="invoice-price" placeholder="Fiyat" step="0.01" style="flex:1;" required>
                <button type="button" class="remove-item-btn" style="background:#ef4444;">Sil</button>
            </div>`;
            calculateInvoiceTotal();
            loadInvoices();
        } else {
            alert('Fatura kesilemedi');
        }
    });

    async function viewInvoice(id) {
        const res = await fetch(`${API_INVOICES}/${id}`);
        const inv = await res.json();
        let itemsHtml = '<ul>';
        inv.items.forEach(item => {
            itemsHtml += `<li>${item.product_name} - ${item.quantity} adet x ${item.unit_price} TL = ${item.total} TL</li>`;
        });
        itemsHtml += '</ul>';
        alert(`Fatura No: ${inv.invoice_no}\nMüşteri: ${inv.customer_name}\nTarih: ${inv.invoice_date}\nToplam: ${inv.total_amount} TL\nÜrünler:\n${itemsHtml}`);
    }

    document.getElementById('refreshInvoicesBtn').addEventListener('click', loadInvoices);
    document.getElementById('refreshReportsBtn').addEventListener('click', loadReports);
    document.getElementById('exportExcelBtn').addEventListener('click', () => { window.location.href = '/export/excel'; });

    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }

    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };

    loadProducts();
    loadSales();
    loadReports();
    loadInvoices();
</script>
</body>
</html>
'''

# API: Ürünler (marka eklendi)
@app.route('/api/products', methods=['GET'])
@login_required
def get_products():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT id, name, brand, purchase_price, selling_price, stock FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1], 'brand': r[2], 'purchase_price': r[3], 'selling_price': r[4], 'stock': r[5]} for r in rows])

@app.route('/api/products', methods=['POST'])
@login_required
def add_product():
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('INSERT INTO products (name, brand, purchase_price, selling_price, stock) VALUES (?,?,?,?,?)',
              (data['name'], data['brand'], data['purchase_price'], data['selling_price'], data.get('stock', 0)))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['PUT'])
@login_required
def update_product(id):
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('UPDATE products SET name=?, brand=?, purchase_price=?, selling_price=?, stock=? WHERE id=?',
              (data['name'], data['brand'], data['purchase_price'], data['selling_price'], data['stock'], id))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['DELETE'])
@login_required
def delete_product(id):
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('DELETE FROM products WHERE id=?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

# Satış API (kar marjı yok, sadece fiyat)
@app.route('/api/sales', methods=['GET'])
@login_required
def get_sales():
    conn = sqlite3.connect('depo.db')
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

    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT stock FROM products WHERE id=?', (product_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': 'Ürün bulunamadı'}), 404
    current_stock = row[0]
    if current_stock < quantity:
        conn.close()
        return jsonify({'error': f'Yetersiz stok (Mevcut: {current_stock})'}), 400
    new_stock = current_stock - quantity
    c.execute('UPDATE products SET stock=? WHERE id=?', (new_stock, product_id))
    c.execute('INSERT INTO sales (product_id, quantity, selling_price, sale_date, canceled) VALUES (?,?,?,?,0)',
              (product_id, quantity, selling_price, sale_date))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/sales/<int:sale_id>/cancel', methods=['POST'])
@login_required
def cancel_sale(sale_id):
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT product_id, quantity FROM sales WHERE id=? AND canceled=0', (sale_id,))
    sale = c.fetchone()
    if not sale:
        conn.close()
        return jsonify({'error': 'Satış bulunamadı'}), 404
    product_id, quantity = sale
    c.execute('UPDATE products SET stock = stock + ? WHERE id=?', (quantity, product_id))
    c.execute('UPDATE sales SET canceled=1 WHERE id=?', (sale_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

# Raporlar (kar hesaplama için purchase_price kullanılır)
@app.route('/api/reports', methods=['GET'])
@login_required
def get_reports():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    today = datetime.now().strftime('%Y-%m-%d')
    week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')

    c.execute('''
        SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(quantity * selling_price),0), COALESCE(SUM(quantity * (selling_price - p.purchase_price)),0)
        FROM sales
        JOIN products p ON sales.product_id = p.id
        WHERE DATE(sale_date) = ? AND canceled = 0
    ''', (today,))
    daily = c.fetchone()

    c.execute('''
        SELECT COALESCE(SUM(quantity),0), COALESCE(SUM(quantity * selling_price),0), COALESCE(SUM(quantity * (selling_price - p.purchase_price)),0)
        FROM sales
        JOIN products p ON sales.product_id = p.id
        WHERE DATE(sale_date) >= ? AND canceled = 0
    ''', (week_ago,))
    weekly = c.fetchone()
    conn.close()
    return jsonify({
        'daily': {'total_quantity': daily[0], 'total_revenue': daily[1], 'total_profit': daily[2]},
        'weekly': {'total_quantity': weekly[0], 'total_revenue': weekly[1], 'total_profit': weekly[2]}
    })

# Excel export (ürün ve satış)
@app.route('/export/excel', methods=['GET'])
@login_required
def export_excel():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT id, name, brand, purchase_price, selling_price, stock FROM products ORDER BY id')
    products = c.fetchall()
    c.execute('''
        SELECT sales.id, products.name, sales.quantity, sales.selling_price, sales.sale_date
        FROM sales
        JOIN products ON sales.product_id = products.id
        WHERE sales.canceled = 0
        ORDER BY sales.id DESC
    ''')
    sales = c.fetchall()
    conn.close()
    wb = Workbook()
    ws_products = wb.active
    ws_products.title = "Ürünler"
    ws_products.append(['ID', 'Ürün Adı', 'Marka', 'Giriş Fiyatı', 'Satış Fiyatı', 'Stok'])
    for p in products:
        ws_products.append(list(p))
    ws_sales = wb.create_sheet("Satışlar")
    ws_sales.append(['Satış ID', 'Ürün Adı', 'Adet', 'Satış Fiyatı', 'Tarih'])
    for s in sales:
        ws_sales.append(list(s))
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, download_name='depo_satislar.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

# Fatura API'leri
@app.route('/api/invoices', methods=['GET'])
@login_required
def get_invoices():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT id, invoice_no, customer_name, invoice_date, total_amount FROM invoices ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'invoice_no': r[1], 'customer_name': r[2], 'invoice_date': r[3], 'total_amount': r[4]} for r in rows])

@app.route('/api/invoices/<int:invoice_id>', methods=['GET'])
@login_required
def get_invoice_detail(invoice_id):
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT invoice_no, customer_name, invoice_date, total_amount FROM invoices WHERE id=?', (invoice_id,))
    inv = c.fetchone()
    if not inv:
        conn.close()
        return jsonify({'error': 'Fatura bulunamadı'}), 404
    c.execute('SELECT product_name, quantity, unit_price, total FROM invoice_items WHERE invoice_id=?', (invoice_id,))
    items = c.fetchall()
    conn.close()
    return jsonify({
        'invoice_no': inv[0],
        'customer_name': inv[1],
        'invoice_date': inv[2],
        'total_amount': inv[3],
        'items': [{'product_name': i[0], 'quantity': i[1], 'unit_price': i[2], 'total': i[3]} for i in items]
    })

@app.route('/api/invoices', methods=['POST'])
@login_required
def create_invoice():
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Yeni fatura numarası oluştur (basit: INV-YYYYMMDD-XXXX)
    today = datetime.now().strftime('%Y%m%d')
    c.execute("SELECT COUNT(*) FROM invoices WHERE invoice_no LIKE ?", (f'INV-{today}-%',))
    count = c.fetchone()[0] + 1
    invoice_no = f'INV-{today}-{count:04d}'
    c.execute('INSERT INTO invoices (invoice_no, customer_name, invoice_date, total_amount) VALUES (?,?,?,?)',
              (invoice_no, data['customer_name'], data['invoice_date'], data['total_amount']))
    invoice_id = c.lastrowid
    for item in data['items']:
        c.execute('INSERT INTO invoice_items (invoice_id, product_name, quantity, unit_price, total) VALUES (?,?,?,?,?)',
                  (invoice_id, item['product_name'], item['quantity'], item['unit_price'], item['total']))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok', 'invoice_no': invoice_no})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
