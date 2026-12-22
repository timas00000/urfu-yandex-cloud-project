const API_URL = 'http://' + ['89', '169', '156', '182'].join('.') + '/api/passes';

let allPasses = [];

const STATUS_LABELS = {
    available: { text: 'На вахте', badge: 'badge-available' },
    issued: { text: 'Выдано', badge: 'badge-issued' },
    blocked: { text: 'Заблокировано', badge: 'badge-blocked' }
};

async function loadPasses() {
    try {
        const res = await fetch(API_URL);
        allPasses = await res.json();
        updateStats();
        renderPasses();
    } catch (e) {
        document.getElementById('passes-list').innerHTML =
            '<div class="card">Ошибка подключения к API балансировщика. Проверьте адрес ALB.</div>';
    }
}

function updateStats() {
    document.getElementById('stat-total').textContent = allPasses.length;
    document.getElementById('stat-avail').textContent = allPasses.filter(i => i.status === 'available').length;
    document.getElementById('stat-issued').textContent = allPasses.filter(i => i.status === 'issued').length;
}

function renderPasses() {
    const query = document.getElementById('search-input').value.toLowerCase().trim();
    const filter = document.getElementById('filter-status').value;

    const filtered = allPasses.filter(item => {
        const matchesStatus = filter === 'all' || item.status === filter;
        const matchesQuery =
            item.room_or_pass.toLowerCase().includes(query) ||
            item.building.toLowerCase().includes(query) ||
            (item.holder && item.holder.toLowerCase().includes(query));
        return matchesStatus && matchesQuery;
    });

    const list = document.getElementById('passes-list');
    if (!filtered.length) {
        list.innerHTML = '<div class="card" style="grid-column:1/-1;text-align:center;color:#64748b;">Записей пока нет. Добавьте первый ключ или гостевой пропуск!</div>';
        return;
    }

    list.innerHTML = filtered.map(item => {
        const st = STATUS_LABELS[item.status] || STATUS_LABELS.available;
        return `
        <div class="pass-card status-${item.status}">
            <div>
                <div class="pass-header">
                    <h4 class="pass-title">${escapeHtml(item.room_or_pass)}</h4>
                    <span class="badge ${st.badge}">${st.text}</span>
                </div>
                <div class="pass-meta">${escapeHtml(item.building)} · <strong>${escapeHtml(item.access_type)}</strong></div>
            </div>

            <div class="holder-box">
                ${item.status === 'issued'
                    ? `На руках: <strong>${escapeHtml(item.holder || 'Не указано')}</strong>`
                    : item.status === 'blocked'
                        ? `Статус: <strong>Доступ аннулирован / утерян</strong>`
                        : `Хранится в ключнице на посту охраны`}
            </div>

            <div class="pass-actions">
                ${item.status !== 'issued'
                    ? `<button class="btn-issue" onclick="issuePass(${item.id})">Выдать</button>`
                    : `<button class="btn-return" onclick="returnPass(${item.id})">Принять</button>`}
                ${item.status !== 'blocked'
                    ? `<button class="btn-block" onclick="blockPass(${item.id})">Блок</button>`
                    : `<button class="btn-return" onclick="returnPass(${item.id})">Разблок.</button>`}
                <button class="btn-qr" onclick="showQr(${item.id})">QR-пропуск</button>
                <button class="btn-del" onclick="deletePass(${item.id})">Удалить</button>
            </div>
        </div>
        `;
    }).join('');
}

async function createPass() {
    const room_or_pass = document.getElementById('pass-room').value.trim();
    const building = document.getElementById('pass-building').value;
    const access_type = document.getElementById('pass-type').value;

    if (!room_or_pass) {
        return alert('Укажите номер аудитории или гостевого пропуска');
    }

    await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ room_or_pass, building, access_type, status: 'available', holder: '' })
    });

    document.getElementById('pass-room').value = '';
    loadPasses();
}

async function issuePass(id) {
    const holder = prompt('Кому выдаётся ключ / пропуск? (ФИО преподавателя, студента или гостя):');
    if (holder === null || !holder.trim()) return;

    await fetch(`${API_URL}/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: 'issued', holder: holder.trim() })
    });
    loadPasses();
}

async function returnPass(id) {
    await fetch(`${API_URL}/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: 'available', holder: '' })
    });
    loadPasses();
}

async function blockPass(id) {
    await fetch(`${API_URL}/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: 'blocked', holder: '' })
    });
    loadPasses();
}

async function deletePass(id) {
    if (!confirm('Удалить запись из базы Serverless YDB?')) return;
    await fetch(`${API_URL}/${id}`, { method: 'DELETE' });
    loadPasses();
}

function showQr(id) {
    const item = allPasses.find(i => i.id === id);
    if (!item) return;

    document.getElementById('qr-title').textContent = item.room_or_pass;
    document.getElementById('qr-subtitle').textContent = `${item.building} · ${item.access_type}`;

    const box = document.getElementById('qr-box');
    box.innerHTML = '';
    const qrPayload = `URFU-ACCESS | ${item.room_or_pass} | ${item.building} | Status: ${item.status}`;
    new QRCode(box, { text: qrPayload, width: 180, height: 180 });

    document.getElementById('qr-modal').style.display = 'flex';
}

function closeQrModal(event) {
    if (event.target.id === 'qr-modal') {
        document.getElementById('qr-modal').style.display = 'none';
    }
}

function escapeHtml(str) {
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
}

loadPasses();
