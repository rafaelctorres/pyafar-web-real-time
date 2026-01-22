"""
static/script.js - JavaScript Frontend

Gerencia:
- Drag-and-drop de arquivos
- Upload para Flask
- Polling de status
- Barra de progresso
- Download de resultado
"""

// ============================================================================
// ELEMENTOS DOM
// ============================================================================

const videoDropZone = document.getElementById('videoDropZone');
const videoInput = document.getElementById('videoInput');
const videoInfo = document.getElementById('videoInfo');
const videoName = document.getElementById('videoName');

const uploadBtn = document.getElementById('uploadBtn');
const uploadSection = document.getElementById('uploadSection');
const processingSection = document.getElementById('processingSection');
const resultSection = document.getElementById('resultSection');
const errorSection = document.getElementById('errorSection');

const downloadBtn = document.getElementById('downloadBtn');
const resetBtn = document.getElementById('resetBtn');
const errorResetBtn = document.getElementById('errorResetBtn');

const progressBar = document.getElementById('progressBar');
const processingStatus = document.getElementById('processingStatus');

// ============================================================================
// VARIÁVEIS GLOBAIS
// ============================================================================

let selectedVideo = null;
let downloadUrl = null;
let jobId = null;


// ============================================================================
// FUNÇÕES UTILITÁRIAS
// ============================================================================

function showSection(section) {
    """Mostra uma seção e esconde as outras"""
    [uploadSection, processingSection, resultSection, errorSection].forEach(s => {
        s.classList.add('hidden');
    });
    section.classList.remove('hidden');
}

function updateUploadBtn() {
    """Ativa/desativa botão de upload conforme arquivo selecionado"""
    uploadBtn.disabled = !selectedVideo;
}

function formatFileSize(bytes) {
    """Converte bytes para MB com 2 casas decimais"""
    return (bytes / (1024 * 1024)).toFixed(2);
}


// ============================================================================
// DRAG & DROP
// ============================================================================

function setupDragDrop(dropZone, input, onFile) {
    """Configura drag-and-drop para um elemento"""
    
    // Click para selecionar
    dropZone.addEventListener('click', () => {
        input.click();
    });

    // File input change
    input.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            onFile(e.target.files[0]);
        }
    });

    // Dragover
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    // Dragleave
    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('drag-over');
    });

    // Drop
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        if (e.dataTransfer.files.length > 0) {
            onFile(e.dataTransfer.files[0]);
        }
    });
}

// Configurar drag-drop para vídeo
setupDragDrop(videoDropZone, videoInput, (file) => {
    selectedVideo = file;
    videoName.textContent = `${file.name} (${formatFileSize(file.size)}MB)`;
    videoInfo.classList.remove('hidden');
    updateUploadBtn();
});


// ============================================================================
// UPLOAD E PROCESSAMENTO
// ============================================================================

uploadBtn.addEventListener('click', async () => {
    if (!selectedVideo) {
        alert('Selecione um vídeo');
        return;
    }

    showSection(processingSection);
    uploadBtn.disabled = true;

    const formData = new FormData();
    formData.append('video', selectedVideo);

    try {
        console.log('📤 Enviando vídeo para servidor...');
        
        const response = await fetch('/upload', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || 'Erro no upload');
        }

        console.log('✅ Upload bem-sucedido. Job ID:', data.job_id);

        jobId = data.job_id;
        pollStatus();

    } catch (error) {
        console.error('❌ Erro:', error);
        document.getElementById('errorMessage').textContent = error.message;
        showSection(errorSection);
    } finally {
        uploadBtn.disabled = false;
    }
});


// ============================================================================
// POLLING DE STATUS
// ============================================================================

async function pollStatus() {
    """Verifica status do processamento a cada 1 segundo"""
    
    const maxAttempts = 600; // 10 minutos com polling a cada 1s
    let attempts = 0;

    while (attempts < maxAttempts) {
        try {
            const response = await fetch(`/status/${jobId}`);
            const statusData = await response.json();

            if (!response.ok) {
                throw new Error('Erro ao verificar status');
            }

            const progress = statusData.progress || 0;
            progressBar.style.width = progress + '%';
            processingStatus.textContent = statusData.message;

            console.log(`⏳ Progresso: ${progress}% | ${statusData.message}`);

            // Atualizar steps visuais
            updateSteps(statusData.step);

            // Sucesso
            if (statusData.status === 'completed') {
                console.log('✅ Processamento concluído!');
                downloadUrl = `/download/${statusData.output_file}`;
                downloadBtn.onclick = () => {
                    console.log('📥 Iniciando download...');
                    window.location.href = downloadUrl;
                };
                showSection(resultSection);
                return;
            }
            
            // Erro
            else if (statusData.status === 'error') {
                throw new Error(statusData.message);
            }

            // Continuar polling
            await new Promise(resolve => setTimeout(resolve, 1000));
            attempts++;

        } catch (error) {
            console.error('❌ Erro no polling:', error);
            document.getElementById('errorMessage').textContent = error.message;
            showSection(errorSection);
            return;
        }
    }

    // Timeout
    console.error('❌ Timeout: processamento demorou muito');
    document.getElementById('errorMessage').textContent = 'Timeout: processamento demorou muito';
    showSection(errorSection);
}


// ============================================================================
// ATUALIZAR STEPS VISUAIS
// ============================================================================

function updateSteps(step) {
    """Atualiza ícones dos steps conforme progresso"""
    
    const step1 = document.getElementById('step1');
    const step2 = document.getElementById('step2');
    const step1Icon = document.getElementById('step1Icon');
    const step2Icon = document.getElementById('step2Icon');

    if (!step1 || !step2) return; // Se não tiver steps, ignorar

    if (step === 'extracting') {
        step1.classList.remove('opacity-50');
        step2.classList.add('opacity-50');
        step1Icon.textContent = '⏳';
        step2Icon.textContent = '⏳';
    } 
    else if (step === 'rendering') {
        step1.classList.remove('opacity-50');
        step2.classList.remove('opacity-50');
        step1Icon.textContent = '✅';
        step2Icon.textContent = '⏳';
    } 
    else if (step === 'completed') {
        step1.classList.remove('opacity-50');
        step2.classList.remove('opacity-50');
        step1Icon.textContent = '✅';
        step2Icon.textContent = '✅';
    }
}


// ============================================================================
// RESET / RETRY
// ============================================================================

[resetBtn, errorResetBtn].forEach(btn => {
    btn.addEventListener('click', () => {
        console.log('🔄 Resetando...');
        
        selectedVideo = null;
        downloadUrl = null;
        jobId = null;
        videoInput.value = '';
        videoInfo.classList.add('hidden');
        progressBar.style.width = '0%';
        
        updateUploadBtn();
        showSection(uploadSection);
    });
});


// ============================================================================
// INICIALIZAÇÃO
// ============================================================================

document.addEventListener('DOMContentLoaded', () => {
    console.log('✅ Script carregado com sucesso');
    updateUploadBtn();
});
