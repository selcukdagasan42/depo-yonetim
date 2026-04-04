import os
import sqlite3
from flask import Flask, request, jsonify, render_template_string
from datetime import datetime, timedelta

app = Flask(__name__)

def init_db():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Ürün tablosu (iki depolu)
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        purchase_price REAL NOT NULL,
        margin REAL NOT NULL,
        selling_price REAL NOT NULL,
        stock_depo1 INTEGER DEFAULT 0,
        stock_depo2 INTEGER DEFAULT 0
    )''')
    # Satış tablosu (depo bilgili, iptal durumlu)
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        selling_price REAL NOT NULL,
        depo INTEGER NOT NULL,
        sale_date TEXT NOT NULL,
        canceled INTEGER DEFAULT 0
    )''')
    conn.commit()
    conn.close()

init_db()

def calc_selling_price(purchase_price, margin):
    return purchase_price * (1 + margin / 100)

def calc_margin(purchase_price, selling_price):
    if purchase_price == 0:
        return 0
    return ((selling_price - purchase_price) / purchase_price) * 100

# HTML (sekme, iki depo, raporlar, iptal)
HTML = '''
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Depo & Satış Yönetimi - 2 Depo</title>
    <style>
        * { box-sizing: border-box; font-family: system-ui, sans-serif; }
        body { background: #f1f5f9; margin: 0; padding: 20px; }
        .container { max-width: 1400px; margin: auto; }
        .card { background: white; border-radius: 20px; padding: 24px; margin-bottom: 24px; box-shadow: 0 2px 8px rgba(0,0,0,0.05); }
        h1, h2, h3 { color: #0f172a; margin-top: 0; }
        .tabs { display: flex; gap: 8px; margin-bottom: 24px; border-bottom: 2px solid #e2e8f0; }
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
        @media (max-width:700px){ th,td { font-size: 0.8rem; padding: 8px; } }
    </style>
</head>
<body>
<div class="container">
    <h1>📦 Depo & Satış Yönetimi (2 Depo)</h1>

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
                    <label>Depo</label>
                    <select id="depoSelect" required>
                        <option value="1">Depo 1</option>
                        <option value="2">Depo 2</option>
                    </select>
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
            <h2>📜 Satış Geçmişi (Aktif)</h2>
            <button class="refresh-btn" id="refreshSalesBtn">🔄 Yenile</button>
            <div style="overflow-x: auto;">
                <table>
                    <thead>
                        <tr><th>ID</th><th>Ürün</th><th>Depo</th><th>Adet</th><th>Satış Fiyatı</th><th>Tarih</th><th>İşlem</th></tr>
                    </thead>
                    <tbody id="salesList"><tr><td colspan="7">Yükleniyor...</td></tr>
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
                    <label>Depo 1 Stok</label>
                    <input type="number" id="stock1" step="1" placeholder="Stok Depo 1">
                </div>
                <div class="form-group">
                    <label>Depo 2 Stok</label>
                    <input type="number" id="stock2" step="1" placeholder="Stok Depo 2">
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
                        <tr><th>ID</th><th>Ürün Adı</th><th>Giriş Fiyatı</th><th>Kar Marjı</th><th>Satış Fiyatı</th><th>Depo 1 Stok</th><th>Depo 2 Stok</th><th>İşlemler</th></tr>
                    </thead>
                    <tbody id="productList"><tr><td colspan="8">Yükleniyor...</td></tr>
                </table>
            </div>
        </div>
    </div>

    <!-- RAPOR SEKMESİ -->
    <div id="reports-tab" class="tab-content">
        <div class="card">
            <h2>📈 Günlük & Haftalık Raporlar</h2>
            <div class="report-box">
                <h3>📅 Günlük Rapor (Bugün)</h3>
                <div id="dailyReport" class="report-stats">Yükleniyor...</div>
            </div>
            <div class="report-box">
                <h3>📆 Haftalık Rapor (Son 7 gün)</h3>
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
                <label>Depo 1 Stok</label>
                <input type="number" id="editStock1" step="1">
            </div>
            <div class="form-group">
                <label>Depo 2 Stok</label>
                <input type="number" id="editStock2" step="1">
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

    // Ürünleri yükle
    async function loadProducts() {
        const res = await fetch(API_PRODUCTS);
        currentProducts = await res.json();
        renderProductTable();
        updateProductSelect();
    }

    function renderProductTable() {
        const tbody = document.getElementById('productList');
        if(!currentProducts.length) { tbody.innerHTML='<tr><td colspan="8">Henüz ürün yok</tr>'; return; }
        tbody.innerHTML = currentProducts.map(p => {
            const warn1 = p.stock_depo1 < 20 ? 'stock-warning' : '';
            const warn2 = p.stock_depo2 < 20 ? 'stock-warning' : '';
            return `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${Number(p.purchase_price).toFixed(2)} TL</td>
                <td>${Number(p.margin).toFixed(2)}%</td>
                <td>${Number(p.selling_price).toFixed(2)} TL</td>
                <td class="${warn1}">${p.stock_depo1}</td>
                <td class="${warn2}">${p.stock_depo2}</td>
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
            option.textContent = `${p.name} (D1:${p.stock_depo1} D2:${p.stock_depo2}) - ${Number(p.selling_price).toFixed(2)} TL`;
            option.dataset.price = p.selling_price;
            select.appendChild(option);
        });
    }

    // Satış işlemleri
    async function loadSales() {
        const res = await fetch(API_SALES);
        const sales = await res.json();
        const tbody = document.getElementById('salesList');
        if(!sales.length) { tbody.innerHTML='<tr><td colspan="7">Henüz satış yok</tr>'; return; }
        tbody.innerHTML = sales.map(s => `
            <tr>
                <td>${s.id}</td>
                <td>${escapeHtml(s.product_name)}</td>
                <td>Depo ${s.depo}</td>
                <td>${s.quantity}</td>
                <td>${Number(s.selling_price).toFixed(2)} TL</td>
                <td>${s.sale_date}</td>
                <td><button class="cancel-sale-btn btn-warning" data-id="${s.id}">İptal</button></td>
            </tr>
        `).join('');
        document.querySelectorAll('.cancel-sale-btn').forEach(btn => btn.onclick = () => cancelSale(parseInt(btn.dataset.id)));
    }

    async function cancelSale(saleId) {
        if(!confirm('Satış iptal edilecek, stoklar geri eklenecek. Devam?')) return;
        const res = await fetch(`${API_SALES}/${saleId}/cancel`, { method: 'POST' });
        if(res.ok) {
            loadSales();
            loadProducts();
            alert('Satış iptal edildi, stoklar güncellendi.');
        } else {
            alert('İptal başarısız.');
        }
    }

    document.getElementById('saleForm').onsubmit = async (e) => {
        e.preventDefault();
        const productId = document.getElementById('productSelect').value;
        const depo = parseInt(document.getElementById('depoSelect').value);
        const quantity = parseInt(document.getElementById('quantity').value);
        const sellingPrice = parseFloat(document.getElementById('salePrice').value);
        if(!productId || isNaN(quantity) || quantity<=0 || isNaN(sellingPrice)) {
            alert('Eksik veya hatalı bilgi');
            return;
        }
        const res = await fetch(API_SALES, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ product_id: parseInt(productId), depo, quantity, selling_price: sellingPrice })
        });
        const data = await res.json();
        if(res.ok) {
            document.getElementById('saleMessage').innerHTML = '<span style="color:green;">✅ Satış başarılı!</span>';
            document.getElementById('saleForm').reset();
            loadProducts();
            loadSales();
            setTimeout(() => document.getElementById('saleMessage').innerHTML = '', 3000);
        } else {
            document.getElementById('saleMessage').innerHTML = `<span style="color:red;">❌ Hata: ${data.error}</span>`;
        }
    };

    // Ürün ekleme/düzenleme (iki depo stoklu)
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
        const stock_depo1 = parseInt(document.getElementById('stock1').value) || 0;
        const stock_depo2 = parseInt(document.getElementById('stock2').value) || 0;

        if(!name || isNaN(purchase_price)) return alert('Ürün adı ve giriş fiyatı zorunlu');
        if (isNaN(margin) && isNaN(selling_price)) return alert('Kar marjı veya satış fiyatı girin');
        if (isNaN(margin)) margin = ((selling_price - purchase_price) / purchase_price) * 100;
        if (isNaN(selling_price)) selling_price = purchase_price * (1 + margin / 100);

        await fetch(API_PRODUCTS, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, purchase_price, margin, selling_price, stock_depo1, stock_depo2 })
        });
        document.getElementById('productForm').reset();
        marginInput.value = '';
        sellingPriceInput.value = '';
        loadProducts();
    };

    async function deleteProduct(id) {
        if(!confirm('Ürün silinecek. Satış kayıtları etkilenmez. Emin misiniz?')) return;
        await fetch(`${API_PRODUCTS}/${id}`, { method: 'DELETE' });
        loadProducts();
    }

    async function openEdit(id) {
        const p = currentProducts.find(p => p.id === id);
        if(!p) return;
        document.getElementById('editId').value = p.id;
        document.getElementById('editName').value = p.name;
        document.getElementById('editPrice').value = p.purchase_price;
        document.getElementById('editMargin').value = p.margin;
        document.getElementById('editSellingPrice').value = p.selling_price;
        document.getElementById('editStock1').value = p.stock_depo1;
        document.getElementById('editStock2').value = p.stock_depo2;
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
        const stock_depo1 = parseInt(document.getElementById('editStock1').value) || 0;
        const stock_depo2 = parseInt(document.getElementById('editStock2').value) || 0;

        if (isNaN(margin) && isNaN(selling_price)) return alert('Kar marjı veya satış fiyatı girin');
        if (isNaN(margin)) margin = ((selling_price - purchase_price) / purchase_price) * 100;
        if (isNaN(selling_price)) selling_price = purchase_price * (1 + margin / 100);

        await fetch(`${API_PRODUCTS}/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, purchase_price, margin, selling_price, stock_depo1, stock_depo2 })
        });
        document.getElementById('editModal').style.display = 'none';
        loadProducts();
    };

    // Raporlar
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

    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }

    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };
    document.getElementById('refreshProductsBtn').onclick = loadProducts;
    document.getElementById('refreshSalesBtn').onclick = () => { loadSales(); loadProducts(); };
    document.getElementById('refreshReportsBtn').onclick = loadReports;

    // İlk yüklemeler
    loadProducts();
    loadSales();
</script>
</body>
</html>
'''

@app.route('/')
def index():
    return render_template_string(HTML)

# Ürün API'leri (iki depo stoklu)
@app.route('/api/products', methods=['GET'])
def get_products():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT id, name, purchase_price, margin, selling_price, stock_depo1, stock_depo2 FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1], 'purchase_price': r[2], 'margin': r[3], 'selling_price': r[4], 'stock_depo1': r[5], 'stock_depo2': r[6]} for r in rows])

@app.route('/api/products', methods=['POST'])
def add_product():
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('''INSERT INTO products (name, purchase_price, margin, selling_price, stock_depo1, stock_depo2)
                 VALUES (?,?,?,?,?,?)''',
              (data['name'], data['purchase_price'], data['margin'], data['selling_price'], data.get('stock_depo1', 0), data.get('stock_depo2', 0)))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['PUT'])
def update_product(id):
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('''UPDATE products SET name=?, purchase_price=?, margin=?, selling_price=?, stock_depo1=?, stock_depo2=?
                 WHERE id=?''',
              (data['name'], data['purchase_price'], data['margin'], data['selling_price'], data['stock_depo1'], data['stock_depo2'], id))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['DELETE'])
def delete_product(id):
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('DELETE FROM products WHERE id=?', (id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

# Satış API'leri (depo bazlı, iptal)
@app.route('/api/sales', methods=['GET'])
def get_sales():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('''
        SELECT sales.id, sales.product_id, products.name, sales.quantity, sales.selling_price, sales.depo, sales.sale_date
        FROM sales
        JOIN products ON sales.product_id = products.id
        WHERE sales.canceled = 0
        ORDER BY sales.id DESC
    ''')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'product_id': r[1], 'product_name': r[2], 'quantity': r[3], 'selling_price': r[4], 'depo': r[5], 'sale_date': r[6]} for r in rows])

@app.route('/api/sales', methods=['POST'])
def add_sale():
    data = request.json
    product_id = data['product_id']
    depo = data['depo']
    quantity = data['quantity']
    selling_price = data['selling_price']
    sale_date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Stok kontrolü
    stock_col = f'stock_depo{depo}'
    c.execute(f'SELECT {stock_col} FROM products WHERE id=?', (product_id,))
    row = c.fetchone()
    if not row:
        conn.close()
        return jsonify({'error': 'Ürün bulunamadı'}), 404
    current_stock = row[0]
    if current_stock < quantity:
        conn.close()
        return jsonify({'error': f'Yetersiz stok (Depo {depo} : {current_stock} adet)'}), 400

    # Stok düş
    new_stock = current_stock - quantity
    c.execute(f'UPDATE products SET {stock_col}=? WHERE id=?', (new_stock, product_id))
    # Satış kaydı ekle
    c.execute('INSERT INTO sales (product_id, quantity, selling_price, depo, sale_date, canceled) VALUES (?,?,?,?,?,0)',
              (product_id, quantity, selling_price, depo, sale_date))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/sales/<int:sale_id>/cancel', methods=['POST'])
def cancel_sale(sale_id):
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Satışı bul
    c.execute('SELECT product_id, quantity, depo FROM sales WHERE id=? AND canceled=0', (sale_id,))
    sale = c.fetchone()
    if not sale:
        conn.close()
        return jsonify({'error': 'Satış bulunamadı veya zaten iptal'}), 404
    product_id, quantity, depo = sale
    # Stok geri ekle
    stock_col = f'stock_depo{depo}'
    c.execute(f'UPDATE products SET {stock_col} = {stock_col} + ? WHERE id=?', (quantity, product_id))
    # Satışı iptal et
    c.execute('UPDATE sales SET canceled=1 WHERE id=?', (sale_id,))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

# Raporlar (günlük, haftalık)
@app.route('/api/reports', methods=['GET'])
def get_reports():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    today = datetime.now().strftime('%Y-%m-%d')
    week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')

    # Günlük rapor (iptal edilmemiş satışlar)
    c.execute('''
        SELECT SUM(quantity), SUM(quantity * selling_price), SUM(quantity * (selling_price - p.purchase_price))
        FROM sales
        JOIN products p ON sales.product_id = p.id
        WHERE DATE(sale_date) = ? AND canceled = 0
    ''', (today,))
    daily = c.fetchone()
    daily_qty = daily[0] or 0
    daily_rev = daily[1] or 0.0
    daily_profit = daily[2] or 0.0

    # Haftalık rapor
    c.execute('''
        SELECT SUM(quantity), SUM(quantity * selling_price), SUM(quantity * (selling_price - p.purchase_price))
        FROM sales
        JOIN products p ON sales.product_id = p.id
        WHERE DATE(sale_date) >= ? AND canceled = 0
    ''', (week_ago,))
    weekly = c.fetchone()
    weekly_qty = weekly[0] or 0
    weekly_rev = weekly[1] or 0.0
    weekly_profit = weekly[2] or 0.0

    conn.close()
    return jsonify({
        'daily': {'total_quantity': daily_qty, 'total_revenue': daily_rev, 'total_profit': daily_profit},
        'weekly': {'total_quantity': weekly_qty, 'total_revenue': weekly_rev, 'total_profit': weekly_profit}
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
