/**
 * script.js v3.1
 * Frontend para PyAFAR Web App com Painel Interativo
 * Fluxo: Upload → Análise → Escolha do Usuário → Dashboard OU Renderização
 */

// ============================================================================
// ELEMENTOS DO DOM
// ============================================================================

const uploadSection = document.getElementById('uploadSection');
const processingSection = document.getElementById('processingSection');
const choiceSection = document.getElementById('choiceSection');
const resultSection = document.getElementById('resultSection');
const errorSection = document.getElementById('errorSection');

const videoDropZone = document.getElementById('videoDropZone');
const videoInput = document.getElementById('videoInput');
const videoInfo = document.getElementById('videoInfo');
const videoName = document.getElementById('videoName');
const uploadBtn = document.getElementById('uploadBtn');

const progressBar = document.getElementById('progressBar');
const processingStatus = document.getElementById('processingStatus');

// Botões da tela de escolha
const dashboardBtn = document.getElementById('dashboardBtn');
const renderBtn = document.getElementById('renderBtn');

// Botões de download
const downloadBtn = document.getElementById('downloadBtn');
const errorResetBtn = document.getElementById('errorResetBtn');

// Steps
const step1 = document.getElementById('step1');
const step2 = document.getElementById('step2');
const step3 = document.getElementById('step3');
const step1Icon = document.getElementById('step1Icon');
const step2Icon = document.getElementById('step2Icon');
const step3Icon = document.getElementById('step3Icon');

// ============================================================================
// VARIÁVEIS GLOBAIS
// ============================================================================

let selectedFile = null;
let jobId = null;
let currentJobId = null;
let downloadUrl = null;
let renderingRequested = false;
let uploadMode = 'full'; // 'full' ou 'quick'
let selectedCSV = null;
let selectedVideoQuick = null;

// ============================================================================
// FUNÇÕES AUXILIARES GERAIS
// ============================================================================

function hideAllSections() {
    [uploadSection, processingSection, choiceSection, resultSection, errorSection].forEach(section => {
        if (section) section.classList.add('hidden');
    });
}

function showSection(section) {
    hideAllSections();
    if (section) section.classList.remove('hidden');
}

function setProgress(percent) {
    if (progressBar) {
        progressBar.style.width = percent + '%';
    }
}

function setStep(stepNumber, icon) {
    const stepIcon = document.getElementById(`step${stepNumber}Icon`);
    const stepDiv = document.getElementById(`step${stepNumber}`);
    
    if (stepIcon) {
        stepIcon.textContent = icon;
    }
    
    if (stepDiv) {
        if (icon === '✅') {
            stepDiv.style.opacity = '1';
            stepDiv.style.color = '#10b981';
        } else if (icon === '⏳') {
            stepDiv.style.opacity = '1';
            stepDiv.style.color = '#3b82f6';
        } else {
            stepDiv.style.opacity = '0.5';
        }
    }
}

function updateSteps(currentStep) {
    // Reset all steps
    if (step1) step1.classList.add('opacity-50');
    if (step2) step2.classList.add('opacity-50');
    if (step3) step3.classList.add('opacity-50');
    
    if (step1Icon) step1Icon.textContent = '⏳';
    if (step2Icon) step2Icon.textContent = '⏳';
    if (step3Icon) step3Icon.textContent = '⏳';

    if (currentStep >= 1) {
        if (step1) step1.classList.remove('opacity-50');
        if (step1Icon) step1Icon.textContent = currentStep === 1 ? '⏳' : '✅';
    }

    if (currentStep >= 2) {
        if (step2) step2.classList.remove('opacity-50');
        if (step2Icon) step2Icon.textContent = currentStep === 2 ? '⏳' : '✅';
    }

    if (currentStep >= 3) {
        if (step3) step3.classList.remove('opacity-50');
        if (step3Icon) step3Icon.textContent = currentStep === 3 ? '⏳' : '✅';
    }
}

function updateStepsByStatus(statusData) {
    const status = statusData.status;
    const step = statusData.step;
    
    if (status === 'processing') {
        if (step === 'extracting') {
            updateSteps(1);
        } else if (step === 'analyzing') {
            updateSteps(2);
        }
    } else if (status === 'analysis_completed') {
        updateSteps(2);
    } else if (status === 'rendering') {
        updateSteps(2);
        if (step1Icon) step1Icon.textContent = '✅';
        if (step2Icon) step2Icon.textContent = '✅';
        if (step3Icon) step3Icon.textContent = '⏳';
    } else if (status === 'completed') {
        updateSteps(3);
    }
}

// ============================================================================
// MODO DE UPLOAD (FULL vs QUICK)
// ============================================================================

function switchUploadMode(mode) {
    uploadMode = mode;
    
    const tabFull = document.getElementById('tabFullProcess');
    const tabQuick = document.getElementById('tabQuickUpload');
    const modeFull = document.getElementById('fullProcessMode');
    const modeQuick = document.getElementById('quickUploadMode');
    
    if (!tabFull || !tabQuick || !modeFull || !modeQuick) return;
    
    if (mode === 'full') {
        tabFull.classList.add('border-blue-600', 'text-blue-600');
        tabFull.classList.remove('border-transparent', 'text-gray-500');
        tabQuick.classList.remove('border-purple-600', 'text-purple-600');
        tabQuick.classList.add('border-transparent', 'text-gray-500');
        
        modeFull.classList.remove('hidden');
        modeQuick.classList.add('hidden');
    } else {
        tabQuick.classList.add('border-purple-600', 'text-purple-600');
        tabQuick.classList.remove('border-transparent', 'text-gray-500');
        tabFull.classList.remove('border-blue-600', 'text-blue-600');
        tabFull.classList.add('border-transparent', 'text-gray-500');
        
        modeQuick.classList.remove('hidden');
        modeFull.classList.add('hidden');
    }
    
    console.log('🔄 Modo alterado para:', mode);
}

// ============================================================================
// UPLOAD COMPLETO - DRAG & DROP
// ============================================================================

if (videoDropZone && videoInput) {
    videoDropZone.addEventListener('click', () => {
        videoInput.click();
    });

    videoDropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        videoDropZone.classList.add('border-blue-500', 'bg-blue-50');
    });

    videoDropZone.addEventListener('dragleave', () => {
        videoDropZone.classList.remove('border-blue-500', 'bg-blue-50');
    });

    videoDropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        videoDropZone.classList.remove('border-blue-500', 'bg-blue-50');
        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleFileSelect(files[0]);
        }
    });

    videoInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleFileSelect(e.target.files[0]);
        }
    });
}

function handleFileSelect(file) {
    // Validação básica
    const validTypes = ['video/mp4', 'video/avi', 'video/quicktime', 'video/x-msvideo'];
    if (!validTypes.includes(file.type) && !file.name.match(/\.(mp4|avi|mov)$/i)) {
        alert('Por favor, selecione um arquivo de vídeo válido (MP4, AVI, MOV)');
        return;
    }

    // Validação de tamanho (2GB)
    const maxSize = 2 * 1024 * 1024 * 1024;
    if (file.size > maxSize) {
        alert('O arquivo é muito grande. Tamanho máximo: 2GB');
        return;
    }

    selectedFile = file;
    if (videoName) videoName.textContent = file.name;
    if (videoInfo) videoInfo.classList.remove('hidden');
    if (uploadBtn) uploadBtn.disabled = false;
    console.log('✅ Arquivo selecionado:', file.name, `(${(file.size / 1024 / 1024).toFixed(2)} MB)`);
}

// ============================================================================
// PROCESSAMENTO COMPLETO
// ============================================================================

if (uploadBtn) {
    uploadBtn.addEventListener('click', async () => {
        if (!selectedFile) {
            alert('Selecione um vídeo primeiro!');
            return;
        }

        const modelType = document.querySelector('input[name="modelType"]:checked')?.value || 'adults';
        console.log('🔬 Modelo selecionado:', modelType);

        const formData = new FormData();
        formData.append('video', selectedFile);
        formData.append('model', modelType);

        showSection(processingSection);
        updateSteps(0);

        try {
            console.log('📤 Enviando vídeo para servidor...');
            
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
            currentJobId = jobId;
            console.log('✅ Upload concluído. Job ID:', jobId);
            console.log('⏳ Iniciando polling de status...');

            await pollStatus();

        } catch (error) {
            console.error('❌ Erro no upload:', error);
            if (document.getElementById('errorMessage')) {
                document.getElementById('errorMessage').textContent = error.message;
            }
            showSection(errorSection);
        }
    });
}

// ============================================================================
// POLLING DE STATUS
// ============================================================================

async function pollStatus() {
    const maxAttempts = 600;
    const intervalMs = 1000;
    const maxConsecutiveErrors = 10;
    let attempts = 0;
    let consecutiveErrors = 0;

    while (attempts < maxAttempts) {
        try {
            const response = await fetch(`/api/status/${jobId}`, { cache: "no-store" });

            let statusData = null;
            try {
                statusData = await response.json();
            } catch (e) {
                statusData = null;
            }

            if (!response.ok) {
                const msg = (statusData && (statusData.error || statusData.message)) || "Erro ao verificar status";
                throw new Error(msg);
            }

            consecutiveErrors = 0;

            // Atualiza UI
            const progress = Number(statusData.progress ?? 0);
            setProgress(progress);
            if (processingStatus) {
                processingStatus.textContent = statusData.message || "Processando...";
            }
            console.log(`⏳ Progresso: ${progress}% | ${statusData.message}`);

            // Atualiza steps
            updateStepsByStatus(statusData);

            // Análise completa - mostra escolha
            if (statusData.status === "analysis_completed") {
                console.log("✅ Análise concluída! Aguardando escolha do usuário...");
                showChoiceScreen(jobId);
                return;
            }

            // Renderização concluída
            if (statusData.status === "completed") {
                console.log("✅ Processamento completo!");
                updateSteps(3);
                showResultScreen(statusData);
                return;
            }

            // Erro no job
            if (statusData.status === "error") {
                throw new Error(statusData.error || statusData.message || "Erro desconhecido no processamento");
            }

            await new Promise((resolve) => setTimeout(resolve, intervalMs));
            attempts++;

        } catch (error) {
            consecutiveErrors++;
            console.error("❌ Erro no polling:", error);

            if (consecutiveErrors < maxConsecutiveErrors) {
                await new Promise((resolve) => setTimeout(resolve, intervalMs));
                attempts++;
                continue;
            }

            if (document.getElementById("errorMessage")) {
                document.getElementById("errorMessage").textContent = error.message;
            }
            showSection(errorSection);
            return;
        }
    }

    // Timeout
    console.error("❌ Timeout: processamento demorou mais de 10 minutos");
    if (document.getElementById("errorMessage")) {
        document.getElementById("errorMessage").textContent =
            "Timeout: o processamento demorou muito tempo. O servidor pode ainda estar processando.";
    }
    showSection(errorSection);
}

// ============================================================================
// TELA DE ESCOLHA
// ============================================================================

function showChoiceScreen(jobId) {
    console.log("📊 Mostrando tela de escolha");
    
    const choiceJobIdEl = document.getElementById('choiceJobId');
    if (choiceJobIdEl) choiceJobIdEl.textContent = jobId;
    
    if (dashboardBtn) {
        dashboardBtn.onclick = () => {
            console.log("🎯 Usuário escolheu: Dashboard Interativo");
            window.location.href = `/dashboard?job_id=${jobId}`;
        };
    }
    
    if (renderBtn) {
        renderBtn.onclick = async () => {
            console.log("🎬 Usuário escolheu: Renderizar Vídeo");
            await requestRendering(jobId);
        };
    }
    
    updateSteps(2);
    showSection(choiceSection);
}

async function requestRendering(jobId) {
    try {
        if (renderBtn) renderBtn.disabled = true;
        if (dashboardBtn) dashboardBtn.disabled = true;
        if (renderBtn) renderBtn.textContent = 'Iniciando renderização...';
        
        const response = await fetch(`/api/render/${jobId}`, {
            method: 'POST'
        });
        
        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || 'Erro ao solicitar renderização');
        }
        
        const data = await response.json();
        console.log('✅ Renderização solicitada:', data.message);
        
        renderingRequested = true;
        showSection(processingSection);
        if (processingStatus) processingStatus.textContent = 'Renderizando vídeo com gráficos...';
        setProgress(0);
        
        await pollStatus();
        
    } catch (error) {
        console.error('❌ Erro ao solicitar renderização:', error);
        alert(`Erro: ${error.message}`);
        if (renderBtn) {
            renderBtn.disabled = false;
            renderBtn.textContent = '🎥 Gerar Vídeo com Gráficos';
        }
        if (dashboardBtn) dashboardBtn.disabled = false;
    }
}

// ============================================================================
// TELA DE RESULTADO
// ============================================================================

function showResultScreen(statusData) {
    downloadUrl = `/api/download/${statusData.output_file}`;
    
    if (downloadBtn) {
        downloadBtn.onclick = () => {
            console.log("📥 Iniciando download do vídeo renderizado...");
            window.location.href = downloadUrl;
        };
    }

    const csvBtn = document.getElementById("downloadCsvBtn");
    if (csvBtn) {
        const csvFileName = `${statusData.job_id}_pyafar.csv`;
        csvBtn.onclick = () => {
            console.log("📊 Iniciando download do CSV PyAFAR...");
            window.location.href = `/api/download/${csvFileName}`;
        };
    }

    const statesBtn = document.getElementById("downloadStatesBtn");
    if (statesBtn) {
        const statesFileName = `${statusData.job_id}_affective_states.csv`;
        statesBtn.onclick = () => {
            console.log("🧠 Iniciando download da análise de estados afetivos...");
            window.location.href = `/api/download/${statesFileName}`;
        };
    }

    const viewDashboardBtn = document.getElementById("viewDashboardBtn");
    if (viewDashboardBtn) {
        viewDashboardBtn.onclick = () => {
            console.log("📊 Navegando para o dashboard...");
            window.location.href = `/dashboard?job_id=${statusData.job_id}`;
        };
    }

    showSection(resultSection);
}

// ============================================================================
// UPLOAD RÁPIDO - CSV + VÍDEO
// ============================================================================

const csvDropZone = document.getElementById('csvDropZone');
const csvInput = document.getElementById('csvInput');

if (csvDropZone && csvInput) {
    csvDropZone.addEventListener('click', () => csvInput.click());
    
    csvDropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        csvDropZone.classList.add('border-purple-500', 'bg-purple-100');
    });
    
    csvDropZone.addEventListener('dragleave', () => {
        csvDropZone.classList.remove('border-purple-500', 'bg-purple-100');
    });
    
    csvDropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        csvDropZone.classList.remove('border-purple-500', 'bg-purple-100');
        const file = e.dataTransfer.files[0];
        if (file && file.name.endsWith('.csv')) {
            handleCSVSelection(file);
        } else {
            alert('Por favor, selecione um arquivo CSV válido');
        }
    });
    
    csvInput.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleCSVSelection(e.target.files[0]);
        }
    });
}

function handleCSVSelection(file) {
    selectedCSV = file;
    const csvNameEl = document.getElementById('csvName');
    const csvInfoEl = document.getElementById('csvInfo');
    if (csvNameEl) csvNameEl.textContent = file.name;
    if (csvInfoEl) csvInfoEl.classList.remove('hidden');
    checkQuickUploadReady();
    console.log('📊 CSV selecionado:', file.name);
}

const videoDropZoneQuick = document.getElementById('videoDropZoneQuick');
const videoInputQuick = document.getElementById('videoInputQuick');

if (videoDropZoneQuick && videoInputQuick) {
    videoDropZoneQuick.addEventListener('click', () => videoInputQuick.click());
    
    videoDropZoneQuick.addEventListener('dragover', (e) => {
        e.preventDefault();
        videoDropZoneQuick.classList.add('border-purple-500', 'bg-purple-100');
    });
    
    videoDropZoneQuick.addEventListener('dragleave', () => {
        videoDropZoneQuick.classList.remove('border-purple-500', 'bg-purple-100');
    });
    
    videoDropZoneQuick.addEventListener('drop', (e) => {
        e.preventDefault();
        videoDropZoneQuick.classList.remove('border-purple-500', 'bg-purple-100');
        const file = e.dataTransfer.files[0];
        if (file && file.type.startsWith('video/')) {
            handleVideoQuickSelection(file);
        } else {
            alert('Por favor, selecione um arquivo de vídeo válido');
        }
    });
    
    videoInputQuick.addEventListener('change', (e) => {
        if (e.target.files.length > 0) {
            handleVideoQuickSelection(e.target.files[0]);
        }
    });
}

function handleVideoQuickSelection(file) {
    selectedVideoQuick = file;
    const videoNameQuickEl = document.getElementById('videoNameQuick');
    const videoInfoQuickEl = document.getElementById('videoInfoQuick');
    if (videoNameQuickEl) videoNameQuickEl.textContent = file.name;
    if (videoInfoQuickEl) videoInfoQuickEl.classList.remove('hidden');
    checkQuickUploadReady();
    console.log('🎥 Vídeo selecionado:', file.name);
}

function checkQuickUploadReady() {
    const btn = document.getElementById('quickUploadBtn');
    if (btn) {
        btn.disabled = !(selectedCSV && selectedVideoQuick);
        if (!btn.disabled) {
            console.log('✅ Upload rápido pronto!');
        }
    }
}

const quickUploadBtn = document.getElementById('quickUploadBtn');
if (quickUploadBtn) {
    quickUploadBtn.addEventListener('click', async () => {
        if (!selectedCSV || !selectedVideoQuick) {
            alert('Por favor, selecione o CSV e o vídeo');
            return;
        }
        
        console.log('⚡ Iniciando upload rápido...');
        
        const formData = new FormData();
        formData.append('csv', selectedCSV);
        formData.append('video', selectedVideoQuick);
        
        try {
            hideAllSections();
            showSection(processingSection);
            
            if (processingStatus) processingStatus.textContent = 'Enviando arquivos...';
            setProgress(20);
            setStep(1, '⏳');
            
            const response = await fetch('/api/quick-upload', {
                method: 'POST',
                body: formData
            });
            
            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || 'Erro no upload');
            }
            
            const data = await response.json();
            jobId = data.job_id;
            currentJobId = data.job_id;
            
            console.log('📊 Job ID:', jobId);
            
            if (processingStatus) processingStatus.textContent = 'Analisando estados afetivos...';
            setProgress(60);
            setStep(1, '✅');
            setStep(2, '⏳');
            
            await pollStatus();
            
        } catch (error) {
            console.error('❌ Erro no upload rápido:', error);
            hideAllSections();
            showSection(errorSection);
            if (document.getElementById('errorMessage')) {
                document.getElementById('errorMessage').textContent = error.message;
            }
        }
    });
}

// ============================================================================
// RESET DE ERROS
// ============================================================================

if (errorResetBtn) {
    errorResetBtn.addEventListener('click', () => {
        selectedFile = null;
        jobId = null;
        currentJobId = null;
        downloadUrl = null;
        renderingRequested = false;
        selectedCSV = null;
        selectedVideoQuick = null;
        
        if (videoInput) videoInput.value = '';
        if (csvInput) csvInput.value = '';
        if (videoInputQuick) videoInputQuick.value = '';
        if (videoInfo) videoInfo.classList.add('hidden');
        if (uploadBtn) uploadBtn.disabled = true;
        setProgress(0);
        showSection(uploadSection);
        console.log('🔄 Interface resetada');
    });
}

// ============================================================================
// INICIALIZAÇÃO
// ============================================================================

console.log('🚀 PyAFAR Web App v3.1 inicializado');
console.log('📋 Modelos disponíveis: Adults, Infants');
console.log('🆕 Novo fluxo: Análise → Escolha → Dashboard OU Renderização');
console.log('⚡ Upload Rápido disponível');
