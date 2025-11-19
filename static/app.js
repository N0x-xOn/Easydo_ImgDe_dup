// API 基础 URL
const API_BASE_URL = window.location.origin;

// 全局状态
let selectedImages = new Set();
let currentContextImage = null;
let allImages = [];
let allGroups = [];
let lastClickedImageId = null;

// 图片缓存管理
const imageCache = new Map();
const MAX_CACHE_SIZE = 50; // 最大缓存图片数

// Intersection Observer 用于懒加载
let imageObserver = null;

// 初始化
document.addEventListener('DOMContentLoaded', function () {
    initializeApp();
});

async function initializeApp() {
    // 初始化 Intersection Observer
    initializeImageObserver();

    // 加载统计信息
    await loadStatistics();

    // 加载所有图片
    await loadAllImages();

    // 加载相似组
    await loadSimilarGroups();

    // 初始化上传功能
    initializeUpload();

    // 初始化右键菜单
    initializeContextMenu();

    // 初始化 FancyBox
    Fancybox.bind("[data-fancybox]", {
        Toolbar: {
            display: {
                left: ["infobar"],
                middle: [
                    "zoomIn",
                    "zoomOut",
                    "toggle1to1",
                    "rotateCCW",
                    "rotateCW",
                    "flipX",
                    "flipY",
                ],
                right: ["slideshow", "thumbs", "close"],
            },
        },
        Images: {
            zoom: true,
        },
        Thumbs: {
            autoStart: true,
        },
        on: {
            close: () => {
                // 关闭时清理缓存
                cleanImageCache();
            }
        }
    });
}

// 初始化图片观察器
function initializeImageObserver() {
    const options = {
        root: null,
        rootMargin: '200px', // 提前200px开始加载
        threshold: 0.01
    };

    imageObserver = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
            if (entry.isIntersecting) {
                const img = entry.target;
                const src = img.dataset.src;
                if (src && !img.src) {
                    img.src = src;
                    img.removeAttribute('data-src');
                }
                imageObserver.unobserve(img);
            }
        });
    }, options);
}

// 清理图片缓存
function cleanImageCache() {
    if (imageCache.size > MAX_CACHE_SIZE) {
        const keysToDelete = Array.from(imageCache.keys()).slice(0, imageCache.size - MAX_CACHE_SIZE);
        keysToDelete.forEach(key => {
            const url = imageCache.get(key);
            if (url && url.startsWith('blob:')) {
                URL.revokeObjectURL(url);
            }
            imageCache.delete(key);
        });
    }
}

// 加载统计信息
async function loadStatistics() {
    try {
        const response = await axios.get(`${API_BASE_URL}/api/statistics/light`);
        if (response.data.success) {
            const stats = response.data.statistics;
            document.getElementById('statsInfo').textContent =
                `总图片: ${stats.total_images || 0} | 相似组: ${stats.duplicate_groups || 0} | 非相似: ${stats.non_similar_count || 0}`;
        }
    } catch (error) {
        console.error('加载统计信息失败:', error);
        showToast('加载统计信息失败', 'danger');
    }
}

// 加载所有图片
async function loadAllImages() {
    try {
        const response = await axios.get(`${API_BASE_URL}/api/images/light`);
        if (response.data.success) {
            allImages = response.data.images || [];
            renderAllImages(allImages);
        }
    } catch (error) {
        console.error('加载图片失败:', error);
        document.getElementById('allImagesContainer').innerHTML =
            '<div class="alert alert-danger">加载图片失败</div>';
    }
}

// 渲染所有图片
function renderAllImages(images) {
    const container = document.getElementById('allImagesContainer');

    if (!images || images.length === 0) {
        container.innerHTML = '<div class="alert alert-info">暂无图片</div>';
        return;
    }

    container.innerHTML = '';
    images.forEach(image => {
        const imageCard = createImageCard(image);
        container.appendChild(imageCard);
    });
}

// 创建图片卡片
function createImageCard(image) {
    const div = document.createElement('div');
    div.className = 'image-card';
    div.dataset.imageId = image.id;

    const thumbnailUrl = `${API_BASE_URL}/images/${image.id}/thumbnail?size=300`;
    const fullImageUrl = `${API_BASE_URL}/images/${image.id}/file`;

    div.innerHTML = `
        <div class="image-wrapper" data-full-url="${fullImageUrl}">
            <img data-src="${thumbnailUrl}" alt="${image.id}" class="lazy-image">
        </div>
        <div class="image-card-overlay">
            <input type="checkbox" class="image-card-checkbox" onchange="toggleImageSelection('${image.id}')">
        </div>
        <div class="image-card-info">
            <div class="image-card-id">${image.id.substring(0, 16)}...</div>
        </div>
    `;

    // 懒加载图片
    const img = div.querySelector('img');
    if (imageObserver) {
        imageObserver.observe(img);
    } else {
        img.src = img.dataset.src;
    }

    // 点击处理
    const imageWrapper = div.querySelector('.image-wrapper');
    imageWrapper.addEventListener('click', (e) => {
        e.preventDefault();

        // Ctrl/Cmd + 点击：切换选择
        if (e.ctrlKey || e.metaKey) {
            toggleImageSelection(image.id);
        }
        // Shift + 点击：范围选择
        else if (e.shiftKey) {
            rangeSelectImages(image.id, 'images');
        }
        // 单击：查看图片
        else {
            Fancybox.show([{
                src: fullImageUrl,
                type: 'image',
                caption: image.id
            }]);
        }
    });

    // 复选框点击
    const checkbox = div.querySelector('.image-card-checkbox');
    checkbox.addEventListener('click', (e) => {
        e.stopPropagation();
    });

    // 阻止在点击复选框区域时触发选择
    div.querySelector('.image-card-overlay').addEventListener('click', (e) => {
        e.stopPropagation();
    });

    // 右键菜单
    div.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        currentContextImage = image.id;
        showContextMenu(e.pageX, e.pageY);
    });

    return div;
}

// 切换图片选择状态
function toggleImageSelection(imageId) {
    // 查找所有匹配的卡片（可能在"所有图片"和"相似组"中都有）
    const cards = document.querySelectorAll(`[data-image-id="${imageId}"]`);

    if (selectedImages.has(imageId)) {
        selectedImages.delete(imageId);
        cards.forEach(card => {
            card.classList.remove('selected');
            const checkbox = card.querySelector('.image-card-checkbox');
            if (checkbox) checkbox.checked = false;
        });
    } else {
        selectedImages.add(imageId);
        cards.forEach(card => {
            card.classList.add('selected');
            const checkbox = card.querySelector('.image-card-checkbox');
            if (checkbox) checkbox.checked = true;
        });
    }

    // 更新最后点击的图片
    lastClickedImageId = imageId;
}

// 范围选择图片
function rangeSelectImages(imageId, type) {
    // 如果没有上次点击的图片，则只选择当前图片
    if (!lastClickedImageId) {
        toggleImageSelection(imageId);
        return;
    }

    // 获取所有图片卡片
    let cards;
    if (type === 'images') {
        cards = Array.from(document.querySelectorAll('#allImagesContainer .image-card'));
    } else {
        cards = Array.from(document.querySelectorAll('#similarGroupsContainer .group-image-card'));
    }

    // 找到起始和结束索引
    const startIndex = cards.findIndex(card => card.dataset.imageId === lastClickedImageId);
    const endIndex = cards.findIndex(card => card.dataset.imageId === imageId);

    if (startIndex === -1 || endIndex === -1) {
        toggleImageSelection(imageId);
        return;
    }

    // 确定范围
    const minIndex = Math.min(startIndex, endIndex);
    const maxIndex = Math.max(startIndex, endIndex);

    // 选择范围内的所有图片
    for (let i = minIndex; i <= maxIndex; i++) {
        const card = cards[i];
        const id = card.dataset.imageId;

        if (!selectedImages.has(id)) {
            selectedImages.add(id);
            const allMatchingCards = document.querySelectorAll(`[data-image-id="${id}"]`);
            allMatchingCards.forEach(matchCard => {
                matchCard.classList.add('selected');
                const checkbox = matchCard.querySelector('.image-card-checkbox');
                if (checkbox) checkbox.checked = true;
            });
        }
    }

    // 更新最后点击的图片
    lastClickedImageId = imageId;
}

// 全选
function selectAll(type) {
    if (type === 'images') {
        document.querySelectorAll('#allImagesContainer .image-card').forEach(card => {
            const imageId = card.dataset.imageId;
            selectedImages.add(imageId);
            card.classList.add('selected');
            card.querySelector('.image-card-checkbox').checked = true;
        });
    } else if (type === 'groups') {
        document.querySelectorAll('#similarGroupsContainer .group-image-card').forEach(card => {
            const imageId = card.dataset.imageId;
            selectedImages.add(imageId);
            card.classList.add('selected');
            card.querySelector('.image-card-checkbox').checked = true;
        });
    }
}

// 取消全选
function deselectAll(type) {
    if (type === 'images') {
        document.querySelectorAll('#allImagesContainer .image-card').forEach(card => {
            const imageId = card.dataset.imageId;
            selectedImages.delete(imageId);
            card.classList.remove('selected');
            card.querySelector('.image-card-checkbox').checked = false;
        });
    } else if (type === 'groups') {
        document.querySelectorAll('#similarGroupsContainer .group-image-card').forEach(card => {
            const imageId = card.dataset.imageId;
            selectedImages.delete(imageId);
            card.classList.remove('selected');
            card.querySelector('.image-card-checkbox').checked = false;
        });
    }
}

// 删除选中图片
async function deleteSelected(type) {
    if (selectedImages.size === 0) {
        showToast('请先选择要删除的图片', 'warning');
        return;
    }

    if (!confirm(`确定要删除 ${selectedImages.size} 张图片吗？`)) {
        return;
    }

    const deletePromises = Array.from(selectedImages).map(imageId =>
        axios.delete(`${API_BASE_URL}/images/${imageId}`)
    );

    try {
        await Promise.all(deletePromises);
        showToast(`成功删除 ${selectedImages.size} 张图片`, 'success');
        selectedImages.clear();
        await refreshData();
    } catch (error) {
        console.error('删除图片失败:', error);
        showToast('删除图片失败', 'danger');
    }
}

// 加载相似组
async function loadSimilarGroups() {
    const minMembers = document.getElementById('minMembers')?.value || 2;

    try {
        const response = await axios.get(`${API_BASE_URL}/api/groups/light`, {
            params: { min_members: minMembers }
        });

        if (response.data.success) {
            allGroups = response.data.groups || [];
            renderSimilarGroups(allGroups);
        }
    } catch (error) {
        console.error('加载相似组失败:', error);
        document.getElementById('similarGroupsContainer').innerHTML =
            '<div class="alert alert-danger">加载相似组失败</div>';
    }
}

// 渲染相似组
function renderSimilarGroups(groups) {
    const container = document.getElementById('similarGroupsContainer');

    if (!groups || groups.length === 0) {
        container.innerHTML = '<div class="alert alert-info">暂无相似组</div>';
        return;
    }

    container.innerHTML = '';
    groups.forEach(group => {
        const groupCard = createGroupCard(group);
        container.appendChild(groupCard);
    });
}

// 创建相似组卡片
function createGroupCard(group) {
    const div = document.createElement('div');
    div.className = 'group-card';

    div.innerHTML = `
        <div class="group-header">
            <h6 class="group-title">
                <i class="bi bi-collection"></i> 
                组 ID: ${group.group_id.substring(0, 16)}...
            </h6>
            <span class="group-badge">${group.member_count} 张图片</span>
        </div>
        <div class="group-images" id="group-${group.group_id}"></div>
    `;

    const groupImagesContainer = div.querySelector('.group-images');

    group.members.forEach(member => {
        const memberDiv = document.createElement('div');
        memberDiv.className = 'group-image-card';
        memberDiv.dataset.imageId = member.id;

        const thumbnailUrl = `${API_BASE_URL}/images/${member.id}/thumbnail?size=200`;
        const fullImageUrl = `${API_BASE_URL}/images/${member.id}/file`;

        memberDiv.innerHTML = `
            <div class="image-wrapper" data-full-url="${fullImageUrl}">
                <img data-src="${thumbnailUrl}" alt="${member.id}" class="lazy-image">
            </div>
            ${member.is_representative ? '<span class="representative-badge">代表</span>' : ''}
            <div class="image-card-overlay">
                <input type="checkbox" class="image-card-checkbox">
            </div>
        `;

        // 懒加载图片
        const img = memberDiv.querySelector('img');
        if (imageObserver) {
            imageObserver.observe(img);
        } else {
            img.src = img.dataset.src;
        }

        // 点击处理
        const imageWrapper = memberDiv.querySelector('.image-wrapper');
        imageWrapper.addEventListener('click', (e) => {
            e.preventDefault();

            // Ctrl/Cmd + 点击：切换选择
            if (e.ctrlKey || e.metaKey) {
                toggleImageSelection(member.id);
            }
            // Shift + 点击：范围选择
            else if (e.shiftKey) {
                rangeSelectImages(member.id, 'groups');
            }
            // 单击：查看图片（画廊模式）
            else {
                const galleryItems = group.members.map(m => ({
                    src: `${API_BASE_URL}/images/${m.id}/file`,
                    type: 'image',
                    caption: m.id
                }));
                const startIndex = group.members.findIndex(m => m.id === member.id);
                Fancybox.show(galleryItems, { startIndex });
            }
        });

        // 复选框
        const checkbox = memberDiv.querySelector('.image-card-checkbox');
        checkbox.addEventListener('change', (e) => {
            e.stopPropagation();
            toggleImageSelection(member.id);
        });

        // 复选框区域点击不触发图片选择
        const overlay = memberDiv.querySelector('.image-card-overlay');
        overlay.addEventListener('click', (e) => {
            e.stopPropagation();
        });

        groupImagesContainer.appendChild(memberDiv);
    });

    return div;
}

// 初始化上传功能
function initializeUpload() {
    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');

    // 拖拽上传
    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', async (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        const files = Array.from(e.dataTransfer.files).filter(f =>
            f.type.startsWith('image/') || f.name.toLowerCase().endsWith('.zip')
        );
        await uploadFiles(files);
    });

    // 文件选择上传
    fileInput.addEventListener('change', async (e) => {
        const files = Array.from(e.target.files);
        await uploadFiles(files);
        fileInput.value = '';
    });
}

// 上传文件
async function uploadFiles(files) {
    if (files.length === 0) return;

    const progressDiv = document.getElementById('uploadProgress');
    const progressBar = progressDiv.querySelector('.progress-bar');
    const statusText = document.getElementById('uploadStatus');
    const resultsDiv = document.getElementById('uploadResults');

    progressDiv.style.display = 'block';
    resultsDiv.innerHTML = '';

    let completed = 0;
    const total = files.length;

    for (const file of files) {
        try {
            const formData = new FormData();
            formData.append('file', file);

            // 判断是否为压缩包
            const isZip = file.name.toLowerCase().endsWith('.zip');
            const endpoint = isZip ? `${API_BASE_URL}/upload/batch` : `${API_BASE_URL}/upload`;

            const response = await axios.post(endpoint, formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });

            completed++;
            const percent = (completed / total * 100).toFixed(0);
            progressBar.style.width = `${percent}%`;
            statusText.textContent = `已上传 ${completed}/${total}`;

            if (isZip) {
                // 压缩包上传结果
                if (response.data.success) {
                    const { processed, duplicate, failed, total: totalImages } = response.data;
                    resultsDiv.innerHTML += `
                        <div class="alert alert-info alert-sm">
                            <strong>📦 ${file.name}</strong><br>
                            总计: ${totalImages} 张 | 
                            成功: ${processed} 张 | 
                            重复: ${duplicate} 张 | 
                            失败: ${failed} 张
                        </div>
                    `;
                }
            } else {
                // 单个图片上传结果
                if (response.data.success) {
                    resultsDiv.innerHTML += `
                        <div class="alert alert-success alert-sm">
                            ✓ ${file.name} - ${response.data.status === 'duplicate' ? '重复图片' : '上传成功'}
                        </div>
                    `;
                }
            }
        } catch (error) {
            resultsDiv.innerHTML += `
                <div class="alert alert-danger alert-sm">
                    ✗ ${file.name} - ${error.response?.data?.detail || '上传失败'}
                </div>
            `;
        }
    }

    setTimeout(() => {
        progressDiv.style.display = 'none';
        refreshData();
    }, 2000);
}

// 初始化右键菜单
function initializeContextMenu() {
    document.addEventListener('click', () => {
        document.getElementById('contextMenu').style.display = 'none';
    });
}

// 显示右键菜单
function showContextMenu(x, y) {
    const menu = document.getElementById('contextMenu');
    menu.style.display = 'block';
    menu.style.left = `${x}px`;
    menu.style.top = `${y}px`;
}

// 显示图片详情
async function showImageDetails() {
    if (!currentContextImage) return;

    try {
        const response = await axios.get(`${API_BASE_URL}/images/${currentContextImage}`);
        if (response.data.success) {
            const image = response.data.image;
            const group = response.data.group;

            // 使用完整图片
            const modalImage = document.getElementById('modalImage');
            modalImage.src = `${API_BASE_URL}/images/${image.id}/file`;
            modalImage.style.maxWidth = '100%';
            modalImage.style.height = 'auto';

            const detailsHtml = `
                <tr><th>图片ID</th><td style="word-break: break-all;">${image.id}</td></tr>
                <tr><th>组ID</th><td style="word-break: break-all;">${image.group_id}</td></tr>
                <tr><th>存储路径</th><td style="word-break: break-all;">${image.storage_path}</td></tr>
                <tr><th>创建时间</th><td>${image.created_at}</td></tr>
                <tr><th>组成员数</th><td>${group ? group.member_count : 1}</td></tr>
            `;

            document.getElementById('modalImageDetails').innerHTML = detailsHtml;

            const modal = new bootstrap.Modal(document.getElementById('imageDetailsModal'));
            modal.show();
        }
    } catch (error) {
        console.error('获取图片详情失败:', error);
        showToast('获取图片详情失败', 'danger');
    }
}

// 下载图片
function downloadImage() {
    if (!currentContextImage) return;
    window.open(`${API_BASE_URL}/images/${currentContextImage}/file`, '_blank');
}

// 删除图片
async function deleteImage() {
    if (!currentContextImage) return;

    if (!confirm('确定要删除这张图片吗？')) {
        return;
    }

    try {
        await axios.delete(`${API_BASE_URL}/images/${currentContextImage}`);
        showToast('删除成功', 'success');
        await refreshData();
    } catch (error) {
        console.error('删除失败:', error);
        showToast('删除失败', 'danger');
    }
}

// 下载选中图片
async function downloadSelected() {
    if (selectedImages.size === 0) {
        showToast('请先选择要下载的图片', 'warning');
        return;
    }

    showToast('批量下载功能开发中...', 'info');
}

// 下载非相似图片
function downloadNonSimilar() {
    window.location.href = `${API_BASE_URL}/download/non-similar`;
    showToast('正在准备下载...', 'info');
}

// 清理数据库
async function cleanDatabase() {
    if (!confirm('确定要清理数据库吗？此操作将删除所有图片数据，且不可恢复！')) {
        return;
    }

    if (!confirm('最后确认：真的要清理所有数据吗？')) {
        return;
    }

    try {
        const response = await axios.delete(`${API_BASE_URL}/clean`);
        if (response.data.success) {
            showToast(`清理完成：删除了 ${response.data.deleted_records} 条记录`, 'success');
            await refreshData();
        }
    } catch (error) {
        console.error('清理失败:', error);
        showToast('清理失败', 'danger');
    }
}

// 刷新数据
async function refreshData() {
    await loadStatistics();
    await loadAllImages();
    await loadSimilarGroups();
    selectedImages.clear();
}

// 显示提示消息
function showToast(message, type = 'info') {
    const toastHtml = `
        <div class="position-fixed bottom-0 end-0 p-3" style="z-index: 11">
            <div class="toast show align-items-center text-white bg-${type} border-0" role="alert">
                <div class="d-flex">
                    <div class="toast-body">${message}</div>
                    <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button>
                </div>
            </div>
        </div>
    `;

    const toastDiv = document.createElement('div');
    toastDiv.innerHTML = toastHtml;
    document.body.appendChild(toastDiv);

    setTimeout(() => {
        toastDiv.remove();
    }, 3000);
}
