import os
import sqlite3
from flask import Flask, request, jsonify, render_template_string
from datetime import datetime

app = Flask(__name__)

def init_db():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    # Ürün tablosu
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        purchase_price REAL NOT NULL,
        margin REAL NOT NULL,
        selling_price REAL NOT NULL,
        stock INTEGER DEFAULT 0
    )''')
    # Satış tablosu
    c.execute('''CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        selling_price REAL NOT NULL,
        sale_date TEXT NOT NULL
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

HTML = '''
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Depo ve Satış Yönetimi</title>
    <style>
        * { box-sizing: border-box; font-family: system-ui, sans-serif; }
        body { background: #f1f5f9; margin: 0; padding: 20px; }
        .container { max-width: 1400px; margin: auto; }
        .card { background: white; border-radius: 20px; padding: 24px; margin-bottom: 24px; box-shadow: 0 2px 8px rgba(0,0,0,0.05); }
        h1, h2, h3 { color: #0f172a; margin-top: 0; }
        .two-columns { display: flex; gap: 24px; flex-wrap: wrap; }
        .col { flex: 1; min-width: 300px; }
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
        table { width: 100%; border-collapse: collapse; overflow-x: auto; display: block; }
        th, td { padding: 12px; text-align: left; border-bottom: 1px solid #e2e8f0; }
        th { background: #f8fafc; }
        .actions { display: flex; gap: 8px; }
        .edit-btn { background: #f59e0b; }
        .edit-btn:hover { background: #d97706; }
        .delete-btn { background: #ef4444; }
        .delete-btn:hover { background: #dc2626; }
        .refresh-btn { background: #64748b; margin-left: 12px; }
        .modal { display: none; position: fixed; top:0; left:0; width:100%; height:100%; background: rgba(0,0,0,0.5); justify-content: center; align-items: center; }
        .modal-content { background: white; padding: 30px; border-radius: 24px; width: 90%; max-width: 500px; }
        .close { float: right; font-size: 28px; cursor: pointer; }
        .stock-warning { color: #ef4444; font-weight: bold; }
        @media (max-width:700px){ th,td { font-size: 0.8rem; padding: 8px; } }
    </style>
</head>
<body>
<div class="container">
    <h1>📦 Depo & Satış Yönetimi</h1>

    <!-- DEPO BÖLÜMÜ -->
    <div class="card">
        <h2>📋 Depo İşlemleri</h2>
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
            <button type="submit">➕ Ürün Ekle</button>
        </form>
        <div style="margin-top: 20px; overflow-x: auto;">
            <h3>Ürün Listesi</h3>
            <button class="refresh-btn" id="refreshBtn">🔄 Yenile</button>
            <table>
                <thead>
                    <tr><th>ID</th><th>Ürün Adı</th><th>Giriş Fiyatı</th><th>Kar Marjı</th><th>Satış Fiyatı</th><th>Stok</th><th>İşlemler</th></tr>
                </thead>
                <tbody id="productList"><td><td colspan="7">Yükleniyor...</td></tr></tbody>
            </table>
        </div>
    </div>

    <!-- SATIŞ BÖLÜMÜ -->
    <div class="card">
        <h2>💰 Satış Yap</h2>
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
                <input type="number" id="salePrice" step="0.01" placeholder="Satış Fiyatı" required>
            </div>
            <button type="submit" class="btn-success">💸 Satış Yap</button>
        </form>
        <div id="saleMessage" style="margin-top: 10px;"></div>
    </div>

    <!-- SATIŞ GEÇMİŞİ -->
    <div class="card">
        <h2>📜 Satış Geçmişi</h2>
        <button class="refresh-btn" id="refreshSalesBtn">🔄 Yenile</button>
        <div style="overflow-x: auto;">
            <table>
                <thead>
                    <tr><th>ID</th><th>Ürün Adı</th><th>Adet</th><th>Satış Fiyatı</th><th>Tarih</th></tr>
                </thead>
                <tbody id="salesList"><tr><td colspan="5">Yükleniyor...</td></tr></tbody>
            </table>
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
    const API = '/api/products';
    const SALES_API = '/api/sales';
    let currentProducts = [];

    // Ortak fonksiyonlar
    async function loadProducts() {
        const res = await fetch(API);
        currentProducts = await res.json();
        renderProductTable();
        updateProductSelect();
    }

    function renderProductTable() {
        const tbody = document.getElementById('productList');
        if(currentProducts.length===0) { tbody.innerHTML='<tr><td colspan="7">Henüz ürün yok</td></tr>'; return; }
        tbody.innerHTML = currentProducts.map(p => `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${Number(p.purchase_price).toFixed(2)} TL</td>
                <td>${Number(p.margin).toFixed(2)}%</td>
                <td>${Number(p.selling_price).toFixed(2)} TL</td>
                <td class="${p.stock < 5 ? 'stock-warning' : ''}">${p.stock}</td>
                <td class="actions">
                    <button class="edit-btn" data-id="${p.id}">Düzenle</button>
                    <button class="delete-btn" data-id="${p.id}">Sil</button>
                </td>
            </tr>
        `).join('');
        document.querySelectorAll('.edit-btn').forEach(btn => btn.onclick = () => openEdit(parseInt(btn.dataset.id)));
        document.querySelectorAll('.delete-btn').forEach(btn => btn.onclick = () => deleteProduct(parseInt(btn.dataset.id)));
    }

    function updateProductSelect() {
        const select = document.getElementById('productSelect');
        select.innerHTML = '<option value="">-- Ürün Seçin --</option>';
        currentProducts.filter(p => p.stock > 0).forEach(p => {
            const option = document.createElement('option');
            option.value = p.id;
            option.textContent = `${p.name} (Stok: ${p.stock}) - ${Number(p.selling_price).toFixed(2)} TL`;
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

    // Satış yapma
    document.getElementById('saleForm').onsubmit = async (e) => {
        e.preventDefault();
        const productId = document.getElementById('productSelect').value;
        const quantity = parseInt(document.getElementById('quantity').value);
        const sellingPrice = parseFloat(document.getElementById('salePrice').value);
        if (!productId || isNaN(quantity) || quantity <= 0 || isNaN(sellingPrice)) {
            alert('Lütfen ürün, geçerli adet ve satış fiyatı girin');
            return;
        }
        const res = await fetch(SALES_API, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ product_id: parseInt(productId), quantity, selling_price: sellingPrice })
        });
        const data = await res.json();
        if (res.ok) {
            document.getElementById('saleMessage').innerHTML = '<span style="color:green;">✅ Satış başarılı!</span>';
            document.getElementById('saleForm').reset();
            loadProducts();  // stokları güncelle
            loadSales();     // satış geçmişini güncelle
            setTimeout(() => document.getElementById('saleMessage').innerHTML = '', 3000);
        } else {
            document.getElementById('saleMessage').innerHTML = `<span style="color:red;">❌ Hata: ${data.error}</span>`;
        }
    };

    async function loadSales() {
        const res = await fetch(SALES_API);
        const sales = await res.json();
        const tbody = document.getElementById('salesList');
        if (sales.length === 0) { tbody.innerHTML = '<tr><td colspan="5">Henüz satış yok</td></tr>'; return; }
        tbody.innerHTML = sales.map(s => `
            <tr>
                <td>${s.id}</td>
                <td>${escapeHtml(s.product_name)}</td>
                <td>${s.quantity}</td>
                <td>${Number(s.selling_price).toFixed(2)} TL</td>
                <td>${s.sale_date}</td>
            </tr>
        `).join('');
    }

    // Ürün ekleme (önceki ile aynı, sabit fiyat-kar marjı bağlantılı)
    const marginInput = document.getElementById('margin');
    const sellingPriceInput = document.getElementById('sellingPrice');
    const purchasePriceInput = document.getElementById('price');

    function updateFromMargin() {
        let purchase = parseFloat(purchasePriceInput.value);
        let margin = parseFloat(marginInput.value);
        if (!isNaN(purchase) && !isNaN(margin)) {
            let selling = purchase * (1 + margin / 100);
            sellingPriceInput.value = selling.toFixed(2);
        }
    }
    function updateFromSellingPrice() {
        let purchase = parseFloat(purchasePriceInput.value);
        let selling = parseFloat(sellingPriceInput.value);
        if (!isNaN(purchase) && !isNaN(selling) && purchase !== 0) {
            let margin = ((selling - purchase) / purchase) * 100;
            marginInput.value = margin.toFixed(2);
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

        await fetch(API, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name, purchase_price, margin, selling_price, stock}) });
        document.getElementById('productForm').reset();
        marginInput.value = '';
        sellingPriceInput.value = '';
        loadProducts();
    };

    async function deleteProduct(id) {
        if(!confirm('Bu ürünü silmek stok ve satış kayıtlarını etkilemez. Emin misiniz?')) return;
        await fetch(`${API}/${id}`, { method:'DELETE' });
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

        await fetch(`${API}/${id}`, { method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name, purchase_price, margin, selling_price, stock}) });
        document.getElementById('editModal').style.display = 'none';
        loadProducts();
    };

    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }

    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };
    document.getElementById('refreshBtn').onclick = loadProducts;
    document.getElementById('refreshSalesBtn').onclick = loadSales;

    loadProducts();
    loadSales();
</script>
</body>
</html>
'''

@app.route('/')
def index():
    return render_template_string(HTML)

# Ürün API'leri (öncekiyle aynı)
@app.route('/api/products', methods=['GET'])
def get_products():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT * FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    return jsonify([{'id': r[0], 'name': r[1], 'purchase_price': r[2], 'margin': r[3], 'selling_price': r[4], 'stock': r[5]} for r in rows])

@app.route('/api/products', methods=['POST'])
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
def update_product(id):
    data = request.json
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('UPDATE products SET name=?, purchase_price=?, margin=?, selling_price=?, stock=? WHERE id=?',
              (data['name'], data['purchase_price'], data['margin'], data['selling_price'], data.get('stock', 0), id))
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

# Satış API'leri
@app.route('/api/sales', methods=['GET'])
def get_sales():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('''
        SELECT sales.id, sales.product_id, products.name, sales.quantity, sales.selling_price, sales.sale_date
        FROM sales
        JOIN products ON sales.product_id = products.id
        ORDER BY sales.id DESC
    ''')
    rows = c.fetchall()
    conn.close()
    sales = [{'id': r[0], 'product_id': r[1], 'product_name': r[2], 'quantity': r[3], 'selling_price': r[4], 'sale_date': r[5]} for r in rows]
    return jsonify(sales)

@app.route('/api/sales', methods=['POST'])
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
        return jsonify({'error': 'Yetersiz stok'}), 400

    # Stok düş
    new_stock = current_stock - quantity
    c.execute('UPDATE products SET stock=? WHERE id=?', (new_stock, product_id))
    # Satış kaydı ekle
    c.execute('INSERT INTO sales (product_id, quantity, selling_price, sale_date) VALUES (?,?,?,?)',
              (product_id, quantity, selling_price, sale_date))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
