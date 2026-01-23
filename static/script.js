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
    [uploadSection, processingSection, resultSection, errorSection].forEach(s => {
        s.classList.add('hidden');
    });
    section.classList.remove('hidden');
}

function updateUploadBtn() {
    uploadBtn.disabled = !selectedVideo;
}

function formatFileSize(bytes) {
    return (bytes / (1024 * 1024)).toFixed(2);
}

// NOVA FUNÇÃO: Obter modelo selecionado
function getSelectedModel() {
    const selected = document.querySelector('input[name="modelType"]:checked');
    return selected ? selected.value : 'adults';
}

// ============================================================================
// DRAG & DROP
// ============================================================================
function setupDragDrop(dropZone, input, onFile) {
    dropZone.addEventListener('click', () => {
        input.click();
    });
    
    input.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            onFile(e.target.files[0]);
        }
    });
    
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('border-blue-600', 'bg-blue-50');
    });
    
    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('border-blue-600', 'bg-blue-50');
    });
    
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('border-blue-600', 'bg-blue-50');
        if (e.dataTransfer.files.length > 0) {
            onFile(e.dataTransfer.files[0]);
        }
    });
}

setupDragDrop(videoDropZone, videoInput, (file) => {
    selectedVideo = file;
    videoName.textContent = `${file.name} (${formatFileSize(file.size)} MB)`;
    videoInfo.classList.remove('hidden');
    updateUploadBtn();
});

// ============================================================================
// UPLOAD E PROCESSAMENTO
// ============================================================================
uploadBtn.addEventListener('click', async () => {
    if (!selectedFile) {
        alert('Selecione um vídeo primeiro!');
        return;
    }
    
    // Captura tipo de modelo selecionado
    const modelType = document.querySelector('input[name="modelType"]:checked').value;
    console.log('🔬 Modelo selecionado:', modelType);
    
    // Prepara FormData
    const formData = new FormData();
    formData.append('file', selectedFile);         // ✅ CORRIGIDO: 'video' → 'file'
    formData.append('modeltype', modelType);       // ✅ CORRIGIDO: 'model' → 'modeltype'
    
    // Mostra seção de processamento
    showSection(processingSection);
    updateSteps(0);
    
    try {
        console.log('📤 Enviando vídeo para servidor...');
        
        // Upload
        const uploadResponse = await fetch('/api/upload', {
            method: 'POST',
            body: formData
        });
        
        if (!uploadResponse.ok) {
            const errorData = await uploadResponse.json();
            throw new Error(errorData.error || 'Erro no upload');
        }
        
        const uploadData = await uploadResponse.json();
        jobId = uploadData.job_id;
        
        console.log('✅ Upload concluído. Job ID:', jobId);
        console.log('⏳ Iniciando polling de status...');
        
        // Inicia polling
        await pollStatus();
        
    } catch (error) {
        console.error('❌ Erro no upload:', error);
        document.getElementById('errorMessage').textContent = error.message;
        showSection(errorSection);
    }
});



// ============================================================================
// POLLING DE STATUS
// ============================================================================
async function pollStatus() {
    const maxAttempts = 600;
    let attempts = 0;
    
    while (attempts < maxAttempts) {
        try {
            const response = await fetch(`/api/status/${jobId}`);
            const statusData = await response.json();
            
            if (!response.ok) {
                throw new Error('Erro ao verificar status');
            }
            
            const progress = statusData.progress || 0;
            progressBar.style.width = progress + '%';
            processingStatus.textContent = statusData.message;
            console.log(`⏳ Progresso: ${progress}% | ${statusData.message}`);
            updateSteps(statusData.step);
            
            if (statusData.status === 'completed') {
                console.log('✅ Processamento concluído!');
                
                // Botão de vídeo
                downloadUrl = `/api/download/${statusData.output_file}`;
                downloadBtn.onclick = () => {
                    console.log('📥 Iniciando download vídeo...');
                    window.location.href = downloadUrl;
                };
                
                // Botão de CSV
                const csvBtn = document.getElementById('downloadCsvBtn');
                if (csvBtn) {
                    const csvFileName = `${statusData.job_id}_pyafar.csv`;
                    const csvDownloadUrl = `/api/download/${csvFileName}`;
                    csvBtn.onclick = () => {
                        console.log('📥 Iniciando download CSV...');
                        window.location.href = csvDownloadUrl;
                    };
                }
                
                showSection(resultSection);
                return;
            }
            else if (statusData.status === 'error') {
                throw new Error(statusData.error || statusData.message);
            }
            
            await new Promise(resolve => setTimeout(resolve, 1000));
            attempts++;
            
        } catch (error) {
            console.error('❌ Erro no polling:', error);
            document.getElementById('errorMessage').textContent = error.message;
            showSection(errorSection);
            return;
        }
    }
    
    console.error('❌ Timeout');
    document.getElementById('errorMessage').textContent = 'Timeout: processamento demorou muito';
    showSection(errorSection);
}

// ============================================================================
// ATUALIZAR STEPS VISUAIS
// ============================================================================
function updateSteps(step) {
    const step1 = document.getElementById('step1');
    const step2 = document.getElementById('step2');
    const step1Icon = document.getElementById('step1Icon');
    const step2Icon = document.getElementById('step2Icon');
    
    if (!step1 || !step2) return;
    
    if (step === 'extracting') {
        step1.classList.remove('opacity-50');
        step2.classList.add('opacity-50');
        step1Icon.textContent = '⚙️';
        step2Icon.textContent = '⏳';
    }
    else if (step === 'rendering') {
        step1.classList.remove('opacity-50');
        step2.classList.remove('opacity-50');
        step1Icon.textContent = '✅';
        step2Icon.textContent = '🎨';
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
        processingStatus.textContent = 'Iniciando...';
        updateUploadBtn();
        showSection(uploadSection);
    });
});

document.addEventListener('DOMContentLoaded', () => {
    console.log('✅ Script carregado (Versão com Seleção de Modelo)');
    updateUploadBtn();
});
