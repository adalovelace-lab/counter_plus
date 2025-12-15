// Глобальные переменные
let sessionId = null;
let allFiles = []; // Здесь храним все файлы

// Получаем элементы DOM
const dropZone = document.getElementById('drop-zone');
const fileInput = document.getElementById('fileInput');
const fileListDisplay = document.getElementById('fileList');
const uploadBtn = document.getElementById('uploadBtn');

console.log("HR System Scripts Loaded v2.0"); // Проверка в консоли (F12)

// --- Логика Drag and Drop и выбора файлов ---

// 1. Клик по зоне -> вызов стандартного окна выбора
dropZone.addEventListener('click', () => {
    fileInput.click();
});

// 2. Обработка перетаскивания (визуал)
dropZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
});

['dragleave', 'dragend'].forEach(type => {
    dropZone.addEventListener(type, () => dropZone.classList.remove('dragover'));
});

// 3. Бросание файлов (Drop)
dropZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
    if (e.dataTransfer.files.length) {
        handleFiles(e.dataTransfer.files);
    }
});

// 4. Выбор через стандартное диалоговое окно
fileInput.addEventListener('change', () => {
    if (fileInput.files.length) {
        handleFiles(fileInput.files);
        // ВАЖНО: Очищаем input.value, чтобы:
        // а) можно было выбрать тот же файл повторно (если удалил)
        // б) input не хранил свое состояние, а мы управляли всем через массив allFiles
        fileInput.value = ''; 
    }
});

// --- Управление списком файлов ---

function handleFiles(newFiles) {
    // Преобразуем FileList в массив
    const newFilesArray = Array.from(newFiles);
    
    // Фильтрация дубликатов (по имени и размеру)
    // Если файл с таким именем и размером уже есть - пропускаем его
    const uniqueFiles = newFilesArray.filter(newFile => {
        const exists = allFiles.some(existingFile => 
            existingFile.name === newFile.name && existingFile.size === newFile.size
        );
        if (exists) console.log(`Файл ${newFile.name} уже добавлен.`);
        return !exists;
    });

    // Добавляем новые уникальные файлы к старым
    allFiles = [...allFiles, ...uniqueFiles];
    
    // Перерисовываем интерфейс
    updateFileListUI();
}

function removeFile(index) {
    // Удаляем файл из массива по индексу
    allFiles.splice(index, 1);
    // Перерисовываем интерфейс
    updateFileListUI();
}

function updateFileListUI() {
    fileListDisplay.innerHTML = '';
    
    if (allFiles.length === 0) {
        uploadBtn.disabled = true;
        uploadBtn.innerHTML = `<i class="bi bi-play-circle-fill me-2"></i>Начать анализ`;
        return;
    }

    allFiles.forEach((file, index) => {
        const div = document.createElement('div');
        div.className = 'file-item';
        
        // Генерация HTML для каждого файла с кнопкой удаления
        div.innerHTML = `
            <div class="file-info d-flex align-items-center" style="overflow: hidden;">
                <i class="bi bi-file-earmark-text me-2 text-primary fs-5"></i>
                <div class="d-flex flex-column" style="overflow: hidden;">
                    <span class="file-name fw-bold" title="${file.name}" style="white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 250px;">${file.name}</span>
                    <span class="text-muted small" style="font-size: 0.75rem;">${formatSize(file.size)}</span>
                </div>
            </div>
            
            <button type="button" class="btn btn-sm btn-outline-danger border-0" onclick="removeFile(${index})" title="Удалить">
                <i class="bi bi-x-lg"></i>
            </button>
        `;
        fileListDisplay.appendChild(div);
    });

    uploadBtn.disabled = false;
    uploadBtn.innerHTML = `<i class="bi bi-play-circle-fill me-2"></i>Анализировать (${allFiles.length} шт.)`;
}

function formatSize(bytes) {
    if (bytes === 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

// --- Основной процесс (Отправка на сервер) ---

async function uploadFiles() {
    if (allFiles.length === 0) return;

    uploadBtn.disabled = true;
    uploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Загрузка...';

    const formData = new FormData();
    // Берем файлы из НАШЕГО массива, а не из инпута
    for (let i = 0; i < allFiles.length; i++) {
        formData.append("files", allFiles[i]);
    }

    try {
        const response = await fetch('/upload-files/', { method: 'POST', body: formData });
        
        if (!response.ok) throw new Error('Upload failed');
        
        const data = await response.json();
        sessionId = data.session_id;
        
        startGeneration();
    } catch (e) {
        alert("Ошибка загрузки файлов: " + e.message);
        uploadBtn.disabled = false;
        uploadBtn.innerText = 'Попробовать снова';
    }
}

async function startGeneration() {
    switchStep('step-upload', 'step-process');
    
    await fetch(`/start-report-generation/${sessionId}`, { method: 'POST' });
    monitorStatus();
}

function switchStep(fromId, toId) {
    document.getElementById(fromId).classList.remove('active');
    setTimeout(() => {
        document.getElementById(toId).classList.add('active');
    }, 500); 
}

async function monitorStatus() {
    const statusLog = document.getElementById('statusLog');
    const progressBar = document.getElementById('progressBar');
    const progressText = document.getElementById('progressText');

    const interval = setInterval(async () => {
        try {
            const res = await fetch(`/report-status/${sessionId}`);
            const data = await res.json();
            
            progressBar.style.width = data.progress + "%";
            progressText.innerText = data.progress + "%";
            
            // Логика добавления логов (чтобы не дублировалось)
            const lastLog = statusLog.lastElementChild?.innerText || "";
            if (!lastLog.includes(data.stage)) {
                 const logEntry = document.createElement('div');
                 logEntry.innerText = `> ${data.stage}...`;
                 statusLog.appendChild(logEntry);
                 statusLog.scrollTop = statusLog.scrollHeight;
            }

            if (data.done) {
                clearInterval(interval);
                setTimeout(() => switchStep('step-process', 'step-result'), 1000);
                setupDownloadLinks();
            } else if (data.error) {
                clearInterval(interval);
                statusLog.innerHTML += `<div class="text-danger mt-2">> ОШИБКА: ${data.error}</div>`;
                progressBar.classList.add('bg-danger');
            }
        } catch (e) {
            console.error("Status check failed", e);
        }
    }, 2000);
}

function setupDownloadLinks() {
    document.getElementById('downloadPdf').href = `/download-report/${sessionId}?type=pdf`;
    document.getElementById('downloadMd').href = `/download-report/${sessionId}?type=md`;
}