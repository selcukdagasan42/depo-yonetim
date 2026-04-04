from flask import Flask, request, jsonify, render_template_string
import sqlite3
import os

app = Flask(__name__)

# Veritabanını hazırla
def init_db():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        purchase_price REAL NOT NULL,
        margin REAL NOT NULL,
        selling_price REAL NOT NULL,
        stock INTEGER DEFAULT 0
    )''')
    conn.commit()
    conn.close()

init_db()

# Satış fiyatı hesaplama
def calc_selling_price(purchase_price, margin):
    return purchase_price * (1 + margin / 100)

# Ana sayfa (HTML/CSS/JS gömülü)
HTML = '''
<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Depo Yönetim Sistemi</title>
    <style>
        * { box-sizing: border-box; font-family: system-ui, sans-serif; }
        body { background: #f1f5f9; margin: 0; padding: 20px; }
        .container { max-width: 1300px; margin: auto; }
        .card { background: white; border-radius: 20px; padding: 24px; margin-bottom: 24px; box-shadow: 0 2px 8px rgba(0,0,0,0.05); }
        h1, h2 { color: #0f172a; margin-top: 0; }
        form { display: flex; flex-wrap: wrap; gap: 12px; align-items: flex-end; }
        input, button { padding: 10px 16px; border-radius: 10px; border: 1px solid #cbd5e1; font-size: 1rem; }
        button { background: #3b82f6; color: white; border: none; cursor: pointer; font-weight: 600; }
        button:hover { background: #2563eb; }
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
        @media (max-width:700px){ th,td { font-size: 0.8rem; padding: 8px; } }
    </style>
</head>
<body>
<div class="container">
    <div class="card">
        <h1>📦 Depo Yönetim Sistemi</h1>
        <form id="productForm">
            <input type="text" id="name" placeholder="Ürün Adı" required>
            <input type="number" id="price" step="0.01" placeholder="Giriş Fiyatı (TL)" required>
            <input type="number" id="margin" step="0.01" placeholder="Kar Marjı (%)" required>
            <input type="number" id="stock" step="1" placeholder="Stok">
            <button type="submit">➕ Ürün Ekle</button>
        </form>
    </div>

    <div class="card">
        <div style="display: flex; justify-content: space-between; align-items: center;">
            <h2>📋 Ürün Listesi</h2>
            <button class="refresh-btn" id="refreshBtn">🔄 Yenile</button>
        </div>
        <div style="overflow-x: auto;">
            <table>
                <thead>
                    <tr><th>ID</th><th>Ürün Adı</th><th>Giriş Fiyatı</th><th>Kar Marjı</th><th>Satış Fiyatı</th><th>Stok</th><th>İşlemler</th></tr>
                </thead>
                <tbody id="productList"><tr><td colspan="7">Yükleniyor...</td></tr></tbody>
            </table>
        </div>
    </div>
</div>

<div id="editModal" class="modal">
    <div class="modal-content">
        <span class="close">&times;</span>
        <h2>✏️ Ürün Düzenle</h2>
        <form id="editForm">
            <input type="hidden" id="editId">
            <input type="text" id="editName" placeholder="Ürün Adı" required><br><br>
            <input type="number" id="editPrice" step="0.01" placeholder="Giriş Fiyatı" required><br><br>
            <input type="number" id="editMargin" step="0.01" placeholder="Kar Marjı (%)" required><br><br>
            <input type="number" id="editStock" step="1" placeholder="Stok"><br><br>
            <button type="submit">Kaydet</button>
        </form>
    </div>
</div>

<script>
    const API = '/api/products';
    async function loadProducts() {
        const res = await fetch(API);
        const products = await res.json();
        const tbody = document.getElementById('productList');
        if(products.length===0) { tbody.innerHTML='<tr><td colspan="7">Henüz ürün yok</td></tr>'; return; }
        tbody.innerHTML = products.map(p => `
            <tr>
                <td>${p.id}</td>
                <td>${escapeHtml(p.name)}</td>
                <td>${Number(p.purchase_price).toFixed(2)} TL</td>
                <td>${Number(p.margin).toFixed(2)}%</td>
                <td>${Number(p.selling_price).toFixed(2)} TL</td>
                <td>${p.stock}</td>
                <td class="actions">
                    <button class="edit-btn" data-id="${p.id}">Düzenle</button>
                    <button class="delete-btn" data-id="${p.id}">Sil</button>
                </td>
            </tr>
        `).join('');
        document.querySelectorAll('.edit-btn').forEach(btn => btn.onclick = () => openEdit(parseInt(btn.dataset.id)));
        document.querySelectorAll('.delete-btn').forEach(btn => btn.onclick = () => deleteProduct(parseInt(btn.dataset.id)));
    }
    function escapeHtml(str) { return str.replace(/[&<>]/g, function(m){if(m==='&') return '&amp;'; if(m==='<') return '&lt;'; if(m==='>') return '&gt;'; return m;}); }
    document.getElementById('productForm').onsubmit = async (e) => {
        e.preventDefault();
        const name = document.getElementById('name').value.trim();
        const purchase_price = parseFloat(document.getElementById('price').value);
        const margin = parseFloat(document.getElementById('margin').value);
        const stock = parseInt(document.getElementById('stock').value) || 0;
        if(!name || isNaN(purchase_price) || isNaN(margin)) return alert('Eksik bilgi');
        await fetch(API, { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name, purchase_price, margin, stock}) });
        document.getElementById('productForm').reset();
        loadProducts();
    };
    async function deleteProduct(id) {
        if(!confirm('Silmek istediğinize emin misiniz?')) return;
        await fetch(`${API}/${id}`, { method:'DELETE' });
        loadProducts();
    }
    async function openEdit(id) {
        const res = await fetch(API);
        const products = await res.json();
        const p = products.find(p => p.id === id);
        if(!p) return;
        document.getElementById('editId').value = p.id;
        document.getElementById('editName').value = p.name;
        document.getElementById('editPrice').value = p.purchase_price;
        document.getElementById('editMargin').value = p.margin;
        document.getElementById('editStock').value = p.stock;
        document.getElementById('editModal').style.display = 'flex';
    }
    document.getElementById('editForm').onsubmit = async (e) => {
        e.preventDefault();
        const id = parseInt(document.getElementById('editId').value);
        const name = document.getElementById('editName').value.trim();
        const purchase_price = parseFloat(document.getElementById('editPrice').value);
        const margin = parseFloat(document.getElementById('editMargin').value);
        const stock = parseInt(document.getElementById('editStock').value) || 0;
        await fetch(`${API}/${id}`, { method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({name, purchase_price, margin, stock}) });
        document.getElementById('editModal').style.display = 'none';
        loadProducts();
    };
    document.querySelector('.close').onclick = () => document.getElementById('editModal').style.display = 'none';
    window.onclick = (e) => { if(e.target === document.getElementById('editModal')) document.getElementById('editModal').style.display = 'none'; };
    document.getElementById('refreshBtn').onclick = loadProducts;
    loadProducts();
</script>
</body>
</html>
'''

@app.route('/')
def index():
    return render_template_string(HTML)

# API endpoints
@app.route('/api/products', methods=['GET'])
def get_products():
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('SELECT * FROM products ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    products = [{'id': r[0], 'name': r[1], 'purchase_price': r[2], 'margin': r[3], 'selling_price': r[4], 'stock': r[5]} for r in rows]
    return jsonify(products)

@app.route('/api/products', methods=['POST'])
def add_product():
    data = request.json
    name = data['name']
    purchase_price = float(data['purchase_price'])
    margin = float(data['margin'])
    stock = int(data.get('stock', 0))
    selling_price = calc_selling_price(purchase_price, margin)
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('INSERT INTO products (name, purchase_price, margin, selling_price, stock) VALUES (?,?,?,?,?)',
              (name, purchase_price, margin, selling_price, stock))
    conn.commit()
    conn.close()
    return jsonify({'status': 'ok'})

@app.route('/api/products/<int:id>', methods=['PUT'])
def update_product(id):
    data = request.json
    name = data['name']
    purchase_price = float(data['purchase_price'])
    margin = float(data['margin'])
    stock = int(data.get('stock', 0))
    selling_price = calc_selling_price(purchase_price, margin)
    conn = sqlite3.connect('depo.db')
    c = conn.cursor()
    c.execute('UPDATE products SET name=?, purchase_price=?, margin=?, selling_price=?, stock=? WHERE id=?',
              (name, purchase_price, margin, selling_price, stock, id))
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

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)