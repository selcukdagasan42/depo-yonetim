import os
import sqlite3
from flask import Flask, request, jsonify, render_template_string, send_file, session, redirect, url_for
from datetime import datetime, timedelta
from functools import wraps
import io
from openpyxl import Workbook

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'gizli-anahtar-degistir')

# Şifre ayarı (environment variable veya varsayılan)
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')

# Giriş kontrol decorator'ı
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
    # Ürün tablosu (tek depo)
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        purchase_price REAL NOT NULL,
        margin REAL NOT NULL,
        selling_price REAL NOT NULL,
        stock INTEGER DEFAULT 0
    )''')
    # Satış tablosu (iptal durumlu)
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        selling_price REAL NOT NULL,
        sale_date TEXT NOT NULL,
        canceled INTEGER DEFAULT 0
    )''')
    conn.commit()
    conn.close()

init_db()

def calc_selling_price(purchase_price, margin):
    return purchase_price * (1 + margin / 100)

# Login sayfası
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

# Ana sayfa (şifre korumalı)
@app.route('/')
@login_required
def index():
    return render_template_string(MAIN_HTML)

# Ana HTML (tüm özellikler, tek depo, gün filtresi, excel butonu)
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
        @media (max-width:700px){ th,td { font-size: 0.8rem; padding: 8px; } }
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
    </div>

    <!-- SATIŞ SEKMESİ -->
    <div id="sales-tab" class="tab-content active">
        <div class="card">
            <h2>🛒 Yeni Satış</h2>
            <form id="saleForm">
                <div class="form-group">
                    <label>Ürün</label>
                    <select id="productSelect" required>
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
                        <tr><th>ID</th><th>Ürün</th><th>Adet</th><th>Satış Fiyatı</th><th>Tarih</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="salesList"><tr><td colspan="6">Yükleniyor...</td></tr></tbody>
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
                    <label>Giriş Fiyatı (TL)</label>
                    <input type="number" id="price" step="0.01" placeholder="Giriş Fiyatı" required>
                </div>
                <div class="form-group">
                    <label>Kar Marjı (%)</label>
                    <input type="number" id="margin" step="0.01" placeholder="Kar Marjı %">
                </div>
                <div class="form-group">
                    <label>Satış Fiyatı (TL)</label>
                    <input type="number" id="sellingPrice" step="0.01" placeholder="Satış Fiyatı">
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
            <button class="refresh-btn" id="refreshProductsBtn">🔄 Yenile</button>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün Adı</th><th>Giriş Fiyatı</th><th>Kar Marjı</th><th>Satış Fiyatı</th><th>Stok</th><th>İşlemler</th></tr>
                    </thead>
                    <tbody id="productList"><td><td colspan="7">Yükleniyor...</td></tr></tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- RAPOR SEKMESİ -->
    <div id="reports-tab" class="tab-content">
        <div class="card">
            <h2>📈 Günlük & Haftalık Raporlar (Anlık Güncellenir)</h2>
            <div class="report-box">
                <h3>📅 Bugünkü Satışlar</h3>
                <div id="dailyReport" class="report-stats">Yükleniyor...</div>
            </div>
            <div class="report-box">
                <h3>📆 Son 7 Gün Satışları</h3>
                <div id="weeklyReport" class="report-stats">Yükleniyor...</div>
            </div>
            <button class="refresh-btn" id="refreshReportsBtn">🔄 Raporları Yenile</button>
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
                <label>Giriş Fiyatı (TL)</label>
                <input type="number" id="editPrice" step="0.01" required>
            </div>
            <div class="form-group">
                <label>Kar Marjı (%)</label>
                <input type="number" id="editMargin" step="0.01">
            </div>
            <div class="form-group">
                <label>Satış Fiyatı (TL)</label>
                <input type="number" id="editSellingPrice" step="0.01">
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
            if (tabId === 'depot') { loadProducts(); }
            if (tabId === 'reports') { loadReports(); }
        });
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
        if(!sales.length) { tbody.innerHTML='<tr><td colspan="6">Satış yok</td></tr>'; return; }
        tbody.innerHTML = sales.map(s => `
            <tr>
                <td>${s.id}</td>
                <td>${escapeHtml(s.product_name)}</td>
                <td>${s.quantity}</td>
                <td>${Number(s.selling_price).toFixed(2)} TL</td>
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
        updateProductSelect();
    }

    function renderProductTable() {
        const tbody = document.getElementById('productList');
        if(!currentProducts.length) { tbody.innerHTML='<tr><td colspan="7">Henüz ürün yok</td></tr>'; return; }
        tbody.innerHTML = currentProducts.map(p => {
            const warn = p.stock < 20 ? 'stock-warning' : '';
            return `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${Number(p.purchase_price).toFixed(2)} TL</td>
                <td>${Number(p.margin).toFixed(2)}%</td>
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

    function updateProductSelect() {
        const select = document.getElementById('productSelect');
        select.innerHTML = '<option value="">-- Ürün Seçin --</option>';
        currentProducts.forEach(p => {
            const option = document.createElement('option');
            option.value = p.id;
            option.textContent = `${p.name} (Stok:${p.stock}) - ${Number(p.selling_price).toFixed(2)} TL`;
            option.dataset.price = p.selling_price;
            select.appendChild(option);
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
            await loadProducts();
            await loadSales();
            await loadReports();
            setTimeout(() => document.getElementById('saleMessage').innerHTML = '', 3000);
        } else {
            document.getElementById('saleMessage').innerHTML = `<span style="color:red;">❌ Hata: ${data.error}</span>`;
        }
    };

    // Ürün ekleme/düzenleme (kar marjı-satış fiyatı bağlantısı)
    const marginInput = document.getElementById('margin');
    const sellingPriceInput = document.getElementById('sellingPrice');
    const purchasePriceInput = document.getElementById('price');

    function updateFromMargin() {
        let purchase = parseFloat(purchasePriceInput.value);
        let margin = parseFloat(marginInput.value);
        if (!isNaN(purchase) && !isNaN(margin)) {
            sellingPriceInput.value = (purchase * (1 + margin / 100)).toFixed(2);
        }
    }
    function updateFromSellingPrice() {
        let purchase = parseFloat(purchasePriceInput.value);
        let selling = parseFloat(sellingPriceInput.value);
        if (!isNaN(purchase) && !isNaN(selling) && purchase !== 0) {
            marginInput.value = ((selling - purchase) / purchase * 100).toFixed(2);
        }
    }
    marginInput.addEventListener('input', updateFromMargin);
    sellingPriceInput.addEventListener('input', updateFromSellingPrice);
    purchasePriceInput.addEventListener('input', () => {
        if (marginInput.value !== '') updateFromMargin();
        else if (sellingPriceInput.value !== '') updateFromSellingPrice();
    });

    document.getElementById('productForm').onsubmit = async (e) => {
        e.preventDefault();
        const name = document.getElementById('name').value.trim();
        const purchase_price = parseFloat(purchasePriceInput.value);
        let margin = parseFloat(marginInput.value);
        let selling_price = parseFloat(sellingPriceInput.value);
        const stock = parseInt(document.getElementById('stock').value) || 0;

        if(!name || isNaN(purchase_price)) return alert('Ürün adı ve giriş fiyatı zorunlu');
        if (isNaN(margin) && isNaN(selling_price)) return alert('Kar marjı veya satış fiyatı girin');
        if (isNaN(margin)) margin = ((selling_price - purchase_price) / purchase_price) * 100;
        if (isNaN(selling_price)) selling_price = purchase_price * (1 + margin / 100);

        await fetch(API_PRODUCTS, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, purchase_price, margin, selling_price, stock })
        });
        document.getElementById('productForm').reset();
        marginInput.value = '';
        sellingPriceInput.value = '';
        await loadProducts();
        await loadReports(); // raporlar güncellensin
    };

    async function deleteProduct(id) {
        if(!confirm('Ürün silinecek. Satış kayıtları etkilenmez. Emin misiniz?')) return;
        await fetch(`${API_PRODUCTS}/${id}`, { method: 'DELETE' });
        await loadProducts();
        await loadReports();
    }

    async function openEdit(id) {
        const p = currentProducts.find(p => p.id === id);
        if(!p) return;
        document.getElementById('editId').value = p.id;
        document.getElementById('editName').value = p.name;
        document.getElementById('editPrice').value = p.purchase_price;
        document.getElementById('editMargin').value = p.margin;
        document.getElementById('editSellingPrice').value = p.selling_price;
        document.getElementById('editStock').value = p.stock;
        document.getElementById('editModal').style.display = 'flex';

        const editMargin = document.getElementById('editMargin');
        const editSelling = document.getElementById('editSellingPrice');
        const editPrice = document.getElementById('editPrice');
        const updateEditFromMargin = () => {
            let pur = parseFloat(editPrice.value);
            let mar = parseFloat(editMargin.value);
            if (!isNaN(pur) && !isNaN(mar)) editSelling.value = (pur * (1 + mar/100)).toFixed(2);
        };
        const updateEditFromSelling = () => {
            let pur = parseFloat(editPrice.value);
            let sel = parseFloat(editSelling.value);
            if (!isNaN(pur) && !isNaN(sel) && pur !== 0) editMargin.value = ((sel - pur) / pur * 100).toFixed(2);
        };
        editMargin.oninput = updateEditFromMargin;
        editSelling.oninput = updateEditFromSelling;
        editPrice.oninput = () => {
            if (editMargin.value !== '') updateEditFromMargin();
            else if (editSelling.value !== '') updateEditFromSelling();
        };
    }

    document.getElementById('editForm').onsubmit = async (e) => {
        e.preventDefault();
        const id = parseInt(document.getElementById('editId').value);
        const name = document.getElementById('editName').value.trim();
        const purchase_price = parseFloat(document.getElementById('editPrice').value);
        let margin = parseFloat(document.getElementById('editMargin').value);
        let selling_price = parseFloat(document.getElementById('editSellingPrice').value);
        const stock = parseInt(document.getElementById('editStock').value) || 0;

        if (isNaN(margin) && isNaN(selling_price)) return alert('Kar marjı veya satış fiyatı girin');
        if (isNaN(margin)) margin = ((selling_price - purchase_price) / purchase_price) * 100;
        if (isNaN(selling_price)) selling_price = purchase_price * (1 + margin / 100);

        await fetch(`${API_PRODUCTS}/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, purchase_price, margin, selling_price, stock })
        });
        document.getElementById('editModal').style.display = 'none';
        await loadProducts();
        await loadReports();
    };

    async function loadReports() {
        const res = await fetch(API_REPORTS);
        const reports = await res.json();
        const daily = reports.daily;
        const weekly = reports.weekly;
        document.getElementById('dailyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${daily.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${daily.total_revenue.toFixed(2)} TL</div>
            <div class="stat-card">📈 Kar: ${daily.total_profit.toFixed(2)} TL</div>
        `;
        document.getElementById('weeklyReport').innerHTML = `
            <div class="stat-card">📦 Toplam Satış Adedi: ${weekly.total_quantity}</div>
            <div class="stat-card">💰 Ciro: ${weekly.total_revenue.toFixed(2)} TL</div>
            <div class="stat-card">📈 Kar: ${weekly.total_profit.toFixed(2)} TL</div>
        `;
    }

    // Excel İndirme
    document.getElementById('exportExcelBtn').addEventListener('click', () => {
        window.location.href = '/export/excel';
    });

    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }

    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };
    document.getElementById('refreshProductsBtn').onclick = () => { loadProducts(); loadReports(); };
    document.getElementById('refreshReportsBtn').onclick = loadReports;

    // İlk yüklemeler
    loadProducts();
    loadSales();
    loadReports();
</script>
</body>
</html>
'''

# API: Ürünler (tek depo stok)
@app.route('/api/products', methods=['GET'])
@login_required
def get_products():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT id, name, purchase_price, margin, selling_price, stock FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1], 'purchase_price': r[2], 'margin': r[3], 'selling_price': r[4], 'stock': r[5]} for r in rows])

@app.route('/api/products', methods=['POST'])
@login_required
def add_product():
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('INSERT INTO products (name, purchase_price, margin, selling_price, stock) VALUES (?,?,?,?,?)',
              (data['name'], data['purchase_price'], data['margin'], data['selling_price'], data.get('stock', 0)))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['PUT'])
@login_required
def update_product(id):
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('UPDATE products SET name=?, purchase_price=?, margin=?, selling_price=?, stock=? WHERE id=?',
              (data['name'], data['purchase_price'], data['margin'], data['selling_price'], data['stock'], id))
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

# Satış API (tek depo, iptal)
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
    # Stok kontrolü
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
        return jsonify({'error': 'Satış bulunamadı veya iptal edilmiş'}), 404
    product_id, quantity = sale
    c.execute('UPDATE products SET stock = stock + ? WHERE id=?', (quantity, product_id))
    c.execute('UPDATE sales SET canceled=1 WHERE id=?', (sale_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

# Raporlar (günlük, haftalık)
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

# Excel export
@app.route('/export/excel', methods=['GET'])
@login_required
def export_excel():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Ürünleri al
    c.execute('SELECT id, name, purchase_price, margin, selling_price, stock FROM products ORDER BY id')
    products = c.fetchall()
    # Satışları al (iptal edilmemiş)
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
    # Ürünler sayfası
    ws_products = wb.active
    ws_products.title = "Ürünler"
    ws_products.append(['ID', 'Ürün Adı', 'Giriş Fiyatı (TL)', 'Kar Marjı (%)', 'Satış Fiyatı (TL)', 'Stok'])
    for p in products:
        ws_products.append(list(p))

    # Satışlar sayfası
    ws_sales = wb.create_sheet("Satışlar")
    ws_sales.append(['Satış ID', 'Ürün Adı', 'Adet', 'Satış Fiyatı (TL)', 'Tarih'])
    for s in sales:
        ws_sales.append(list(s))

    # Excel dosyasını memory'de oluştur
    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return send_file(output, download_name='depo_satislar.xlsx', as_attachment=True, mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
