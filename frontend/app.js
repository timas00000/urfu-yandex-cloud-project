const API_URL = 'http://89.169.156.182/api/tasks';

async function loadTasks() {
    const res = await fetch(API_URL);
    const tasks = await res.json();
    const list = document.getElementById('task-list');
    if (!tasks.length) {
        list.innerHTML = '<p style="text-align:center;color:#718096;">Задач пока нет. Добавьте первую!</p>';
        return;
    }
    list.innerHTML = tasks.map(t => `
        <div class="task-item">
            <div>
                <strong class="${t.is_done ? 'task-done' : ''}">${t.title}</strong>
                <div style="font-size:13px;color:#718096;">${t.description || ''}</div>
            </div>
            <div class="actions">
                <button class="btn-done" onclick="toggleDone(${t.id}, ${!t.is_done})">${t.is_done ? 'Вернуть' : 'Готово'}</button>
                <button class="btn-edit" onclick="editTask(${t.id}, '${t.title.replace(/'/g, "\\'")}', '${(t.description || '').replace(/'/g, "\\'")}')">Изм.</button>
                <button class="btn-del" onclick="deleteTask(${t.id})">Удалить</button>
            </div>
        </div>
    `).join('');
}

async function createTask() {
    const title = document.getElementById('title').value.trim();
    const description = document.getElementById('desc').value.trim();
    if (!title) return alert('Введите название задачи');
    await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title, description })
    });
    document.getElementById('title').value = '';
    document.getElementById('desc').value = '';
    loadTasks();
}

async function toggleDone(id, is_done) {
    await fetch(`${API_URL}/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_done })
    });
    loadTasks();
}

async function editTask(id, oldTitle, oldDesc) {
    const title = prompt('Новое название:', oldTitle);
    if (title === null || !title.trim()) return;
    const description = prompt('Новое описание:', oldDesc);
    await fetch(`${API_URL}/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: title.trim(), description: description !== null ? description.trim() : oldDesc })
    });
    loadTasks();
}

async function deleteTask(id) {
    await fetch(`${API_URL}/${id}`, { method: 'DELETE' });
    loadTasks();
}

loadTasks();
