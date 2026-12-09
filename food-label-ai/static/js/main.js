document.addEventListener("DOMContentLoaded", () => {
    const fileInput = document.getElementById("label_image");
    const dropzone = document.getElementById("uploadDropzone");
    const previewContainer = document.getElementById("previewContainer");
    const previewImg = document.getElementById("imagePreview");
    const fileNameLabel = document.getElementById("selectedFileName");
    const uploadForm = document.getElementById("uploadForm");
    const submitBtn = document.getElementById("analyzeSubmitBtn");
    const loadingSpinner = document.getElementById("analysisSpinner");

    if (fileInput && dropzone) {
        const handleFile = (file) => {
            if (!file) return;
            const validTypes = ["image/jpeg", "image/jpg", "image/png"];
            if (!validTypes.includes(file.type)) {
                alert("Please select a valid JPG, JPEG, or PNG image.");
                fileInput.value = "";
                return;
            }
            if (file.size > 10 * 1024 * 1024) {
                alert("File size exceeds 10 MB limit.");
                fileInput.value = "";
                return;
            }

            const reader = new FileReader();
            reader.onload = (e) => {
                if (previewImg && previewContainer) {
                    previewImg.src = e.target.result;
                    previewContainer.classList.remove("d-none");
                }
                if (fileNameLabel) {
                    fileNameLabel.textContent = `${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
                }
            };
            reader.readAsDataURL(file);
        };

        dropzone.addEventListener("click", () => fileInput.click());

        dropzone.addEventListener("dragover", (e) => {
            e.preventDefault();
            dropzone.classList.add("dragover");
        });

        dropzone.addEventListener("dragleave", () => {
            dropzone.classList.remove("dragover");
        });

        dropzone.addEventListener("drop", (e) => {
            e.preventDefault();
            dropzone.classList.remove("dragover");
            if (e.dataTransfer.files.length > 0) {
                fileInput.files = e.dataTransfer.files;
                handleFile(e.dataTransfer.files[0]);
            }
        });

        fileInput.addEventListener("change", () => {
            if (fileInput.files.length > 0) {
                handleFile(fileInput.files[0]);
            }
        });
    }

    if (uploadForm && submitBtn) {
        uploadForm.addEventListener("submit", () => {
            if (fileInput && fileInput.files.length > 0) {
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Running OCR & AI Verification...';
                if (loadingSpinner) {
                    loadingSpinner.classList.remove("d-none");
                }
            }
        });
    }

    // History search filter
    const historySearch = document.getElementById("historySearchInput");
    if (historySearch) {
        historySearch.addEventListener("input", (e) => {
            const q = e.target.value.toLowerCase();
            document.querySelectorAll(".history-row").forEach((row) => {
                const text = row.textContent.toLowerCase();
                row.style.display = text.includes(q) ? "" : "none";
            });
        });
    }
});
