// === 四川信息价 - 前端SPA逻辑 ===

// ==================== 全局状态 ====================
const APP = {
    cities: [],
    currentPage: 'home',
    searchState: { page: 1, perPage: 20, keyword: '', cityId: '', sort: 'name', mode: 'fuzzy' },
    detailState: { name: '', spec: '', cityId: '' },
    compareState: { materials: [], chartInstance: null, trendChart: null },
    trendChartType: 'with_tax',
    selectedFile: null,
    localFavorites: JSON.parse(localStorage.getItem('sc_favorites') || '[]')
};

// ==================== 工具函数 ====================
function formatNumber(num) {
    if (num === null || num === undefined || num === '') return '--';
    const n = parseFloat(num);
    if (isNaN(n)) return num;
    return n.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 4 });
}

function formatInt(num) {
    if (num === null || num === undefined) return '--';
    return parseInt(num).toLocaleString('zh-CN');
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const icons = { success: 'fa-check-circle', error: 'fa-exclamation-circle', info: 'fa-info-circle' };
    toast.innerHTML = `<i class="fas ${icons[type] || icons.info}"></i><span>${message}</span>`;
    container.appendChild(toast);
    setTimeout(() => { toast.style.opacity = '0'; setTimeout(() => toast.remove(), 300); }, 3000);
}

async function apiFetch(url, options = {}) {
    try {
        const response = await fetch(url, options);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const contentType = response.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            return await response.json();
        }
        return response;
    } catch (error) {
        console.error(`API Error [${url}]:`, error);
        throw error;
    }
}

// ==================== 路由系统 ====================
const router = {
    navigate(path) {
        window.location.hash = path;
    },
    getCurrentRoute() {
        const hash = window.location.hash || '#/home';
        const [path, query] = hash.substring(1).split('?');
        const params = {};
        if (query) {
            query.split('&').forEach(p => {
                const [k, v] = p.split('=');
                params[decodeURIComponent(k)] = decodeURIComponent(v || '');
            });
        }
        return { path: path.replace(/^\//, ''), params };
    },
    init() {
        window.addEventListener('hashchange', () => this.handleRoute());
        this.handleRoute();
    },
    handleRoute() {
        const { path, params } = this.getCurrentRoute();
        const pageName = path || 'home';
        
        document.querySelectorAll('.page').forEach(p => { p.classList.remove('active'); p.classList.add('hidden'); });
        const targetPage = document.getElementById(`page-${pageName}`);
        if (targetPage) {
            targetPage.classList.remove('hidden');
            targetPage.classList.add('active');
        }
        
        document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
        const navMap = { home: 'home', search: 'search', detail: 'search', compare: 'compare', workspace: 'workspace' };
        const activeNav = document.querySelector(`.nav-item[data-page="${navMap[pageName] || 'home'}"]`);
        if (activeNav) activeNav.classList.add('active');

        APP.currentPage = pageName;
        this.loadPageData(pageName, params);
    },
    async loadPageData(page, params) {
        switch (page) {
            case 'home': await loadHomePage(); break;
            case 'search': await initSearchPage(); break;
            case 'detail': await loadDetailPage(params); break;
            case 'compare': await initComparePage(); break;
            case 'workspace': await initWorkspace(); break;
        }
    }
};

// ==================== 首页 ====================
async function loadHomePage() {
    try {
        const [dashboard, cities] = await Promise.all([
            apiFetch('/api/dashboard').catch(() => null),
            apiFetch('/api/cities').catch(() => ({ cities: [] }))
        ]);

        APP.cities = cities.cities || [];
        renderCityList(APP.cities);
        populateCitySelects(APP.cities);

        if (dashboard) {
            document.getElementById('total-records').textContent = formatInt(dashboard.total_records);
            document.getElementById('total-cities').textContent = formatInt(dashboard.total_cities || APP.cities.length);
            
            const recentIssues = dashboard.recent_issues || [];
            if (recentIssues.length > 0) {
                document.getElementById('latest-issue').textContent = recentIssues[0].issue_date || '--';
            }

            // 热门材料
            const hotMaterials = dashboard.hot_materials || [];
            renderHotTags(hotMaterials);

            // 最近采集公告
            renderRecentIssues(recentIssues);

            // 分类统计（估算）
            renderCategoryCounts(dashboard);
        }

        // 加载价格涨跌
        if (APP.cities.length > 0) {
            loadPriceChanges(APP.cities[0].id);
        }
    } catch (error) {
        showToast('加载首页数据失败', 'error');
    }
}

function renderCityList(cities) {
    const container = document.getElementById('city-list');
    if (!cities || cities.length === 0) {
        container.innerHTML = '<div class="empty-state" style="padding:20px">暂无数据</div>';
        return;
    }
    container.innerHTML = cities.map(city => `
        <div class="city-item" onclick="searchByCity(${city.id}, '${city.name}')">
            <span class="city-name">${city.name}</span>
            <div class="city-info">
                <div class="city-issue">${city.last_issue_date || '暂无'}</div>
                <div class="city-count">${formatInt(city.total_records)} 条</div>
            </div>
        </div>
    `).join('');
}

function renderHotTags(materials) {
    const container = document.getElementById('hot-materials');
    const defaults = ['水泥', '钢筋', '砂石', '混凝土', '砖', '管材', '电缆', '沥青'];
    const tags = materials.length > 0 ? materials.map(m => typeof m === 'string' ? m : m.name) : defaults;
    container.innerHTML = '<span class="hot-label">热门搜索：</span>' + 
        tags.slice(0, 8).map(t => `<span class="hot-tag" onclick="quickSearch('${t}')">${t}</span>`).join('');
}

function renderRecentIssues(issues) {
    const container = document.getElementById('recent-issues');
    if (!issues || issues.length === 0) {
        container.innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:10px 0">暂无公告</div>';
        return;
    }
    container.innerHTML = issues.slice(0, 8).map(issue => `
        <div class="announcement-item">
            <div class="ann-title">${issue.city_name || ''} - ${issue.issue_date || ''}期</div>
            <div class="ann-date">${issue.material_count ? formatInt(issue.material_count) + ' 条材料' : ''}</div>
        </div>
    `).join('');
}

function renderCategoryCounts(dashboard) {
    const cityStats = dashboard.city_stats || [];
    const totalRecords = dashboard.total_records || 0;
    document.getElementById('cat-tj-count').textContent = formatInt(Math.round(totalRecords * 0.35)) + ' 种';
    document.getElementById('cat-az-count').textContent = formatInt(Math.round(totalRecords * 0.25)) + ' 种';
    document.getElementById('cat-sz-count').textContent = formatInt(Math.round(totalRecords * 0.15)) + ' 种';
    document.getElementById('cat-rg-count').textContent = formatInt(Math.round(totalRecords * 0.1)) + ' 种';
    document.getElementById('cat-jx-count').textContent = formatInt(Math.round(totalRecords * 0.15)) + ' 种';
}

async function loadPriceChanges(cityId) {
    try {
        const data = await apiFetch(`/api/price-changes?city_id=${cityId}&limit=10`);
        const container = document.getElementById('price-changes');
        const changes = data.changes || [];
        if (changes.length === 0) {
            container.innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:10px 0">暂无数据</div>';
            return;
        }
        container.innerHTML = changes.slice(0, 10).map(item => {
            const change = parseFloat(item.change_rate) || 0;
            const cls = change > 0 ? 'change-up' : change < 0 ? 'change-down' : '';
            const arrow = change > 0 ? '↑' : change < 0 ? '↓' : '-';
            return `
                <div class="price-change-item">
                    <span class="change-name">${item.material_name || item.name || ''}</span>
                    <span class="change-value ${cls}">${arrow} ${Math.abs(change).toFixed(2)}%</span>
                </div>
            `;
        }).join('');
    } catch (e) {
        document.getElementById('price-changes').innerHTML = '<div style="color:var(--text-muted);font-size:13px;padding:10px 0">暂无数据</div>';
    }
}

function homeSearch() {
    const keyword = document.getElementById('home-search-input').value.trim();
    if (keyword) {
        router.navigate(`/search?keyword=${encodeURIComponent(keyword)}`);
    }
}

function quickSearch(keyword) {
    router.navigate(`/search?keyword=${encodeURIComponent(keyword)}`);
}

function searchByCity(cityId, cityName) {
    router.navigate(`/search?city_id=${cityId}`);
}

function searchByCategory(category) {
    router.navigate(`/search?keyword=${encodeURIComponent(category)}`);
}

// ==================== 价格查询页 ====================
async function initSearchPage() {
    const { params } = router.getCurrentRoute();
    if (params.keyword) {
        document.getElementById('search-input').value = params.keyword;
        APP.searchState.keyword = params.keyword;
    }
    if (params.city_id) {
        document.getElementById('filter-city').value = params.city_id;
        APP.searchState.cityId = params.city_id;
    }
    if (APP.cities.length === 0) {
        try {
            const data = await apiFetch('/api/cities');
            APP.cities = data.cities || [];
            populateCitySelects(APP.cities);
        } catch (e) {}
    }
    if (APP.searchState.keyword || params.city_id) {
        performSearch();
    }
}

function populateCitySelects(cities) {
    const selects = ['filter-city', 'import-city', 'export-city'];
    selects.forEach(id => {
        const select = document.getElementById(id);
        if (!select) return;
        const currentVal = select.value;
        const firstOption = select.querySelector('option');
        const label = firstOption ? firstOption.textContent : '全部地区';
        select.innerHTML = `<option value="">${label}</option>` + 
            cities.map(c => `<option value="${c.id}">${c.name}</option>`).join('');
        if (currentVal) select.value = currentVal;
    });

    // 比价页城市checkbox
    const checkboxContainer = document.getElementById('city-checkboxes');
    if (checkboxContainer && cities.length > 0) {
        const existing = checkboxContainer.querySelector('.checkbox-label:not(:first-child)');
        if (!existing) {
            checkboxContainer.innerHTML = `
                <label class="checkbox-label">
                    <input type="checkbox" value="all" checked onchange="toggleAllCities(this)"> 全选
                </label>
            ` + cities.map(c => `
                <label class="checkbox-label">
                    <input type="checkbox" value="${c.id}" checked> ${c.name}
                </label>
            `).join('');
        }
    }
}

async function performSearch(page = 1) {
    const keyword = document.getElementById('search-input').value.trim();
    const cityId = document.getElementById('filter-city').value;
    const sort = document.getElementById('filter-sort').value;
    const mode = document.querySelector('input[name="searchMode"]:checked').value;

    APP.searchState = { ...APP.searchState, keyword, cityId, sort, mode, page };

    const tbody = document.getElementById('search-results-body');
    tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><div class="spinner"></div> 搜索中...</td></tr>';

    try {
        let url = `/api/search?keyword=${encodeURIComponent(keyword)}&mode=${mode}&sort=${sort}&page=${page}&per_page=${APP.searchState.perPage}`;
        if (cityId) url += `&city_id=${cityId}`;

        const data = await apiFetch(url);
        const results = data.results || [];
        const total = data.total || 0;

        document.getElementById('search-result-count').textContent = formatInt(total);

        if (results.length === 0) {
            tbody.innerHTML = `
                <tr><td colspan="8" class="empty-state">
                    <i class="fas fa-search" style="font-size:32px;color:var(--text-muted);margin-bottom:12px;display:block"></i>
                    <div>未找到相关结果</div>
                    <div style="font-size:12px;margin-top:8px">建议调整关键词，或尝试<a href="#/workspace" style="color:var(--accent)">人工询价</a></div>
                </td></tr>
            `;
            document.getElementById('search-pagination').innerHTML = '';
            return;
        }

        tbody.innerHTML = results.map(item => {
            const isFav = APP.localFavorites.some(f => f.material_name === item.material_name && f.city_name === (item.city_name || ''));
            return `
                <tr>
                    <td class="material-name-cell">${item.material_name || '--'}</td>
                    <td class="material-spec-cell">${item.specification || '--'}</td>
                    <td>${item.unit || '--'}</td>
                    <td class="price-cell">${formatNumber(item.unit_price)}</td>
                    <td class="price-cell">${formatNumber(item.unit_price_with_tax)}</td>
                    <td>${item.city_name || '--'}</td>
                    <td>${item.issue_date || '--'}</td>
                    <td>
                        <div class="action-btns">
                            <button class="action-btn-mini btn-favorite ${isFav ? 'active' : ''}" 
                                onclick="quickFavorite('${(item.material_name||'').replace(/'/g,"\\'")}','${(item.specification||'').replace(/'/g,"\\'")}','${(item.city_name||'').replace(/'/g,"\\'")}')" 
                                title="收藏">
                                <i class="${isFav ? 'fas' : 'far'} fa-star"></i>
                            </button>
                            <button class="action-btn-mini btn-detail" 
                                onclick="viewDetail('${encodeURIComponent(item.material_name || '')}','${item.city_id || ''}')" 
                                title="查看详情">
                                <i class="fas fa-arrow-right"></i>
                            </button>
                        </div>
                    </td>
                </tr>
            `;
        }).join('');

        renderPagination(total, page, APP.searchState.perPage, 'search');
    } catch (error) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-state"><i class="fas fa-exclamation-triangle" style="color:var(--danger)"></i> 搜索失败，请稍后重试</td></tr>';
    }
}

function renderPagination(total, currentPage, perPage, context) {
    const container = document.getElementById(`${context}-pagination`);
    const totalPages = Math.ceil(total / perPage);
    if (totalPages <= 1) { container.innerHTML = ''; return; }

    let html = '';
    html += `<button class="pagination-btn" ${currentPage <= 1 ? 'disabled' : ''} onclick="${context === 'search' ? 'performSearch' : context}((${currentPage - 1}))"><i class="fas fa-chevron-left"></i></button>`;

    const start = Math.max(1, currentPage - 2);
    const end = Math.min(totalPages, currentPage + 2);

    if (start > 1) {
        html += `<button class="pagination-btn" onclick="${context === 'search' ? 'performSearch(1)' : context + '(1)'}">1</button>`;
        if (start > 2) html += '<span style="padding:0 4px;color:var(--text-muted)">...</span>';
    }

    for (let i = start; i <= end; i++) {
        html += `<button class="pagination-btn ${i === currentPage ? 'active' : ''}" onclick="${context === 'search' ? `performSearch(${i})` : context + `(${i})`}">${i}</button>`;
    }

    if (end < totalPages) {
        if (end < totalPages - 1) html += '<span style="padding:0 4px;color:var(--text-muted)">...</span>';
        html += `<button class="pagination-btn" onclick="${context === 'search' ? `performSearch(${totalPages})` : context + `(${totalPages})`}">${totalPages}</button>`;
    }

    html += `<button class="pagination-btn" ${currentPage >= totalPages ? 'disabled' : ''} onclick="${context === 'search' ? `performSearch(${currentPage + 1})` : context + `(${currentPage + 1})`}"><i class="fas fa-chevron-right"></i></button>`;

    container.innerHTML = html;
}

function viewDetail(nameEncoded, cityId) {
    const name = decodeURIComponent(nameEncoded);
    router.navigate(`/detail?name=${encodeURIComponent(name)}&city_id=${cityId}`);
}

// ==================== 材料详情页 ====================
async function loadDetailPage(params) {
    const name = params.name || '';
    const cityId = params.city_id || '';
    if (!name) {
        showToast('缺少材料名称参数', 'error');
        return;
    }

    APP.detailState = { name, spec: params.spec || '', cityId };
    document.getElementById('breadcrumb-material').textContent = decodeURIComponent(name);

    try {
        const data = await apiFetch(`/api/material/detail?name=${encodeURIComponent(name)}&city_id=${cityId}&months=12`);
        
        // 基础信息
        const current = data.current || [];
        if (current.length > 0) {
            const first = current[0];
            document.getElementById('detail-name').textContent = first.material_name || name;
            document.getElementById('detail-spec').textContent = first.specification || '--';
            document.getElementById('detail-unit').textContent = first.unit || '--';
            document.getElementById('detail-price-notax').textContent = formatNumber(first.unit_price);
            document.getElementById('detail-price-tax').textContent = formatNumber(first.unit_price_with_tax);
            document.getElementById('detail-source').textContent = first.source || '四川省造价信息网';
            document.getElementById('detail-date').textContent = first.issue_date || '--';
        } else {
            document.getElementById('detail-name').textContent = decodeURIComponent(name);
        }

        // 渲染走势图
        renderTrendChart(data.trend || {});

        // 渲染历史价格表
        renderHistoryTable(data.trend || {}, data.changes || []);

    } catch (error) {
        showToast('加载材料详情失败', 'error');
    }
}

function renderTrendChart(trend) {
    const chartDom = document.getElementById('trend-chart');
    if (!chartDom) return;

    if (APP.compareState.trendChart) {
        APP.compareState.trendChart.dispose();
    }

    const chart = echarts.init(chartDom);
    APP.compareState.trendChart = chart;

    const cityNames = Object.keys(trend);
    const series = [];
    const colors = ['#1B3A5C', '#E67E22', '#27AE60', '#E74C3C', '#9B59B6', '#3498DB', '#F39C12', '#1ABC9C'];
    let allDates = new Set();

    cityNames.forEach((cityName, idx) => {
        const cityData = trend[cityName] || [];
        cityData.forEach(d => allDates.add(d.date));
        series.push({
            name: cityName,
            type: 'line',
            data: cityData.map(d => APP.trendChartType === 'with_tax' ? d.price_with_tax : d.price),
            smooth: true,
            lineStyle: { width: 2 },
            itemStyle: { color: colors[idx % colors.length] },
            symbolSize: 6
        });
    });

    const dates = Array.from(allDates).sort();

    const option = {
        tooltip: {
            trigger: 'axis',
            backgroundColor: 'rgba(255,255,255,0.96)',
            borderColor: '#E2E8F0',
            borderWidth: 1,
            textStyle: { color: '#2D3748', fontSize: 12 },
            formatter: function(params) {
                let html = `<div style="font-weight:600;margin-bottom:6px">${params[0].axisValue}</div>`;
                params.forEach(p => {
                    html += `<div style="display:flex;justify-content:space-between;gap:16px">
                        <span>${p.marker} ${p.seriesName}</span>
                        <span style="font-weight:600">${formatNumber(p.value)} 元</span>
                    </div>`;
                });
                return html;
            }
        },
        legend: {
            bottom: 0,
            textStyle: { fontSize: 12 }
        },
        grid: {
            left: 60,
            right: 30,
            top: 20,
            bottom: 50
        },
        xAxis: {
            type: 'category',
            data: dates,
            axisLabel: { fontSize: 11, color: '#718096' },
            axisLine: { lineStyle: { color: '#E2E8F0' } }
        },
        yAxis: {
            type: 'value',
            axisLabel: { fontSize: 11, color: '#718096', formatter: '{value}' },
            splitLine: { lineStyle: { color: '#EDF2F7', type: 'dashed' } }
        },
        series
    };

    chart.setOption(option);
    window.addEventListener('resize', () => chart.resize());
}

function switchChartType(type) {
    APP.trendChartType = type;
    document.querySelectorAll('.chart-toggle').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.type === type);
    });
    // 重新加载详情
    loadDetailPage({ name: APP.detailState.name, city_id: APP.detailState.cityId });
}

function renderHistoryTable(trend, changes) {
    const tbody = document.getElementById('history-table-body');
    const cityNames = Object.keys(trend);
    
    let allRecords = [];
    cityNames.forEach(cityName => {
        (trend[cityName] || []).forEach(d => {
            allRecords.push({
                date: d.date,
                city: cityName,
                price: d.price,
                price_with_tax: d.price_with_tax
            });
        });
    });

    // 按时间倒序
    allRecords.sort((a, b) => (b.date || '').localeCompare(a.date || ''));

    if (allRecords.length === 0) {
        tbody.innerHTML = '<tr><td colspan="5" class="empty-state">暂无历史数据</td></tr>';
        return;
    }

    // 计算涨跌
    const prevPrices = {};
    tbody.innerHTML = allRecords.map((record, idx) => {
        const key = record.city;
        const prevPrice = prevPrices[key];
        let changeHtml = '<span class="price-flat">-</span>';
        if (prevPrice !== undefined && prevPrice !== 0) {
            const change = ((record.price_with_tax - prevPrice) / prevPrice * 100).toFixed(2);
            if (parseFloat(change) > 0) {
                changeHtml = `<span class="price-up">↑${change}%</span>`;
            } else if (parseFloat(change) < 0) {
                changeHtml = `<span class="price-down">↓${Math.abs(change)}%</span>`;
            } else {
                changeHtml = '<span class="price-flat">-</span>';
            }
        }
        prevPrices[key] = record.price_with_tax;

        return `
            <tr>
                <td>${record.date}</td>
                <td>${record.city}</td>
                <td class="price-cell">${formatNumber(record.price)}</td>
                <td class="price-cell">${formatNumber(record.price_with_tax)}</td>
                <td>${changeHtml}</td>
            </tr>
        `;
    }).join('');
}

// ==================== 比价分析页 ====================
async function initComparePage() {
    if (APP.cities.length === 0) {
        try {
            const data = await apiFetch('/api/cities');
            APP.cities = data.cities || [];
            populateCitySelects(APP.cities);
        } catch (e) {}
    }
}

function addCompareMaterial() {
    const input = document.getElementById('compare-input');
    const name = input.value.trim();
    if (!name) return;
    if (APP.compareState.materials.includes(name)) {
        showToast('该材料已在对比列表中', 'info');
        return;
    }
    APP.compareState.materials.push(name);
    input.value = '';
    renderSelectedMaterials();
}

function removeCompareMaterial(name) {
    APP.compareState.materials = APP.compareState.materials.filter(m => m !== name);
    renderSelectedMaterials();
}

function renderSelectedMaterials() {
    const container = document.getElementById('selected-materials');
    container.innerHTML = '<span class="selected-label">已选材料：</span>' +
        (APP.compareState.materials.length === 0 
            ? '<span style="font-size:13px;color:var(--text-muted)">请在上方输入材料名称后回车添加</span>'
            : APP.compareState.materials.map(m => `
                <span class="selected-tag">
                    ${m}
                    <span class="remove-tag" onclick="removeCompareMaterial('${m.replace(/'/g, "\\'")}')">&times;</span>
                </span>
            `).join(''));
}

function toggleAllCities(checkbox) {
    const checkboxes = document.querySelectorAll('#city-checkboxes input[type="checkbox"]:not([value="all"])');
    checkboxes.forEach(cb => { cb.checked = checkbox.checked; });
}

function getSelectedCityIds() {
    const checkboxes = document.querySelectorAll('#city-checkboxes input[type="checkbox"]:checked:not([value="all"])');
    return Array.from(checkboxes).map(cb => cb.value);
}

async function performCompare() {
    const materials = APP.compareState.materials;
    const cityIds = getSelectedCityIds();

    if (materials.length === 0) {
        showToast('请至少添加一个材料', 'error');
        return;
    }
    if (cityIds.length === 0) {
        showToast('请至少选择一个地区', 'error');
        return;
    }

    try {
        const data = await apiFetch(`/api/compare?materials=${materials.map(m => encodeURIComponent(m)).join(',')}&city_ids=${cityIds.join(',')}`);
        const compareData = data.compare || [];

        renderCompareTable(compareData);
        renderCompareChart(compareData);
    } catch (error) {
        showToast('比价数据加载失败', 'error');
    }
}

function renderCompareTable(compareData) {
    const cityIds = getSelectedCityIds();
    const cityNames = APP.cities.filter(c => cityIds.includes(String(c.id))).map(c => c.name);

    const thead = document.getElementById('compare-table-head');
    const tbody = document.getElementById('compare-table-body');

    thead.innerHTML = `<tr>
        <th>材料名称</th>
        ${cityNames.map(c => `<th>${c}</th>`).join('')}
        <th>价差率</th>
    </tr>`;

    if (compareData.length === 0) {
        tbody.innerHTML = '<tr><td colspan="' + (cityNames.length + 2) + '" class="empty-state">暂无比价数据</td></tr>';
        return;
    }

    tbody.innerHTML = compareData.map(item => {
        const prices = (item.data || []).map(d => parseFloat(d.unit_price_with_tax) || 0);
        const maxPrice = Math.max(...prices);
        const minPrice = Math.min(...prices.filter(p => p > 0));
        const diffRate = minPrice > 0 ? ((maxPrice - minPrice) / minPrice * 100).toFixed(2) : '--';

        return `<tr>
            <td style="font-weight:600;color:var(--primary)">${item.material}</td>
            ${cityNames.map((city, idx) => {
                const price = prices[idx] || 0;
                const isMax = price === maxPrice && price > 0;
                const isMin = price === minPrice && price > 0;
                return `<td class="price-cell ${isMax ? 'price-max' : ''} ${isMin ? 'price-min' : ''}">${formatNumber(price)}</td>`;
            }).join('')}
            <td class="diff-rate">${diffRate !== '--' ? diffRate + '%' : '--'}</td>
        </tr>`;
    }).join('');
}

function renderCompareChart(compareData) {
    const chartDom = document.getElementById('compare-chart');
    if (!chartDom) return;

    if (APP.compareState.chartInstance) {
        APP.compareState.chartInstance.dispose();
    }

    const chart = echarts.init(chartDom);
    APP.compareState.chartInstance = chart;

    const colors = ['#1B3A5C', '#E67E22', '#27AE60', '#E74C3C', '#9B59B6', '#3498DB'];
    const series = compareData.map((item, idx) => {
        const cityData = item.data || [];
        return {
            name: item.material,
            type: 'line',
            data: cityData.map(d => d.unit_price_with_tax),
            smooth: true,
            lineStyle: { width: 2 },
            itemStyle: { color: colors[idx % colors.length] },
            symbolSize: 5
        };
    });

    const allDates = new Set();
    compareData.forEach(item => {
        (item.data || []).forEach(d => { if (d.city_name) allDates.add(d.city_name); });
    });

    const option = {
        title: {
            text: '各地市价格对比',
            textStyle: { fontSize: 14, color: '#1B3A5C', fontWeight: 600 },
            left: 10,
            top: 10
        },
        tooltip: {
            trigger: 'axis',
            backgroundColor: 'rgba(255,255,255,0.96)',
            borderColor: '#E2E8F0',
            borderWidth: 1,
            textStyle: { color: '#2D3748', fontSize: 12 }
        },
        legend: {
            bottom: 0,
            textStyle: { fontSize: 12 }
        },
        grid: {
            left: 60,
            right: 30,
            top: 50,
            bottom: 50
        },
        xAxis: {
            type: 'category',
            data: Array.from(allDates),
            axisLabel: { fontSize: 11, color: '#718096' }
        },
        yAxis: {
            type: 'value',
            axisLabel: { fontSize: 11, color: '#718096' },
            splitLine: { lineStyle: { color: '#EDF2F7', type: 'dashed' } }
        },
        series
    };

    chart.setOption(option);
    window.addEventListener('resize', () => chart.resize());
}

// ==================== 工作台 ====================
async function initWorkspace() {
    loadFavorites();
    loadPriceLists();
}

function switchWorkspaceTab(tab) {
    document.querySelectorAll('.workspace-menu-item').forEach(item => {
        item.classList.toggle('active', item.dataset.tab === tab);
    });
    document.querySelectorAll('.ws-panel').forEach(panel => {
        panel.classList.remove('active');
    });
    document.getElementById(`ws-${tab}`).classList.add('active');
}

// 收藏管理
async function loadFavorites() {
    try {
        const data = await apiFetch('/api/favorites');
        const favorites = data.favorites || [];
        renderFavorites(favorites);
    } catch (error) {
        document.getElementById('favorites-list').innerHTML = '<div class="empty-state">加载收藏失败</div>';
    }
}

function renderFavorites(favorites) {
    const container = document.getElementById('favorites-list');
    if (favorites.length === 0) {
        container.innerHTML = '<div class="empty-state" style="padding:40px"><i class="far fa-star" style="font-size:32px;display:block;margin-bottom:12px"></i>暂无收藏</div>';
        return;
    }

    // 按文件夹分组
    const groups = {};
    favorites.forEach(f => {
        const folder = f.folder_name || '默认分组';
        if (!groups[folder]) groups[folder] = [];
        groups[folder].push(f);
    });

    let html = '';
    Object.keys(groups).forEach(folder => {
        html += `<div style="margin-bottom:20px">
            <h4 style="font-size:14px;color:var(--text-secondary);margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid var(--border-light)">
                <i class="fas fa-folder" style="color:var(--accent);margin-right:6px"></i>${folder} (${groups[folder].length})
            </h4>
            <div class="favorites-grid">
                ${groups[folder].map(f => `
                    <div class="favorite-card">
                        <div class="fav-name">${f.material_name || '--'}</div>
                        <div class="fav-spec">${f.specification || ''}</div>
                        <div class="fav-footer">
                            <span class="fav-city">${f.city_name || ''}</span>
                            <span class="fav-delete" onclick="deleteFavorite(${f.id})" title="删除">
                                <i class="fas fa-trash-alt"></i>
                            </span>
                        </div>
                    </div>
                `).join('')}
            </div>
        </div>`;
    });

    container.innerHTML = html;
}

async function deleteFavorite(id) {
    try {
        await apiFetch(`/api/favorites/${id}`, { method: 'DELETE' });
        APP.localFavorites = APP.localFavorites.filter(f => f.id !== id);
        localStorage.setItem('sc_favorites', JSON.stringify(APP.localFavorites));
        loadFavorites();
        showToast('已取消收藏', 'success');
    } catch (error) {
        showToast('删除失败', 'error');
    }
}

function showAddFavoriteModal() {
    document.getElementById('modal-title').textContent = '添加收藏';
    document.getElementById('modal-body').innerHTML = `
        <div class="form-group">
            <label>材料名称</label>
            <input type="text" id="fav-material-name" placeholder="输入材料名称">
        </div>
        <div class="form-group">
            <label>规格型号</label>
            <input type="text" id="fav-specification" placeholder="输入规格型号">
        </div>
        <div class="form-group">
            <label>城市</label>
            <input type="text" id="fav-city-name" placeholder="输入城市名称">
        </div>
        <div class="form-group">
            <label>分组名称</label>
            <input type="text" id="fav-folder-name" placeholder="默认分组">
        </div>
        <div class="form-group">
            <label>备注</label>
            <input type="text" id="fav-note" placeholder="可选备注">
        </div>
        <div style="text-align:right;margin-top:16px">
            <button class="btn-cancel" onclick="closeModal()" style="padding:8px 20px;border:1px solid var(--border);background:white;border-radius:6px;cursor:pointer;margin-right:10px">取消</button>
            <button class="btn-confirm" onclick="saveFavorite()" style="padding:8px 20px;background:var(--primary);color:white;border:none;border-radius:6px;cursor:pointer;font-weight:600">保存</button>
        </div>
    `;
    document.getElementById('modal-overlay').classList.remove('hidden');
}

async function saveFavorite() {
    const data = {
        material_name: document.getElementById('fav-material-name').value.trim(),
        specification: document.getElementById('fav-specification').value.trim(),
        city_name: document.getElementById('fav-city-name').value.trim(),
        folder_name: document.getElementById('fav-folder-name').value.trim() || '默认分组',
        note: document.getElementById('fav-note').value.trim()
    };

    if (!data.material_name) {
        showToast('请输入材料名称', 'error');
        return;
    }

    try {
        await apiFetch('/api/favorites', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });

        // 双写localStorage
        APP.localFavorites.push({ ...data, id: Date.now() });
        localStorage.setItem('sc_favorites', JSON.stringify(APP.localFavorites));

        closeModal();
        loadFavorites();
        showToast('收藏成功', 'success');
    } catch (error) {
        showToast('收藏失败', 'error');
    }
}

async function quickFavorite(name, spec, city) {
    const exists = APP.localFavorites.some(f => f.material_name === name && f.city_name === city);
    if (exists) {
        showToast('已收藏过该材料', 'info');
        return;
    }

    try {
        await apiFetch('/api/favorites', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ material_name: name, specification: spec, city_name: city, folder_name: '默认分组' })
        });
        APP.localFavorites.push({ material_name: name, specification: spec, city_name: city, id: Date.now() });
        localStorage.setItem('sc_favorites', JSON.stringify(APP.localFavorites));
        showToast('收藏成功', 'success');
    } catch (error) {
        showToast('收藏失败', 'error');
    }
}

function favoriteCurrentMaterial() {
    const { name, cityId } = APP.detailState;
    const cityName = APP.cities.find(c => String(c.id) === String(cityId))?.name || '';
    quickFavorite(decodeURIComponent(name), '', cityName);
}

function addToCompare() {
    const name = decodeURIComponent(APP.detailState.name);
    if (!APP.compareState.materials.includes(name)) {
        APP.compareState.materials.push(name);
        showToast('已加入比价', 'success');
    } else {
        showToast('已在比价列表中', 'info');
    }
}

function addToPriceList() {
    showToast('请在工作台-我的价目表中添加', 'info');
}

// 价目表管理
async function loadPriceLists() {
    try {
        const data = await apiFetch('/api/price-lists');
        const lists = data.lists || [];
        renderPriceLists(lists);
    } catch (error) {
        document.getElementById('pricelists-grid').innerHTML = '<div class="empty-state">加载价目表失败</div>';
    }
}

function renderPriceLists(lists) {
    const container = document.getElementById('pricelists-grid');
    if (lists.length === 0) {
        container.innerHTML = '<div class="empty-state" style="padding:40px"><i class="fas fa-list-alt" style="font-size:32px;display:block;margin-bottom:12px"></i>暂无价目表</div>';
        return;
    }

    container.innerHTML = lists.map(list => `
        <div class="pricelist-card">
            <div class="pl-name">${list.name}</div>
            <div class="pl-desc">${list.description || '无描述'}</div>
            <div class="pl-meta">共 ${formatInt(list.items_count || 0)} 条记录</div>
            <div class="pl-actions">
                <button class="pl-btn" onclick="viewPriceList(${list.id})"><i class="fas fa-eye"></i> 查看</button>
                <button class="pl-btn" onclick="exportPriceList(${list.id})"><i class="fas fa-download"></i> 导出</button>
                <button class="pl-btn danger" onclick="deletePriceList(${list.id})"><i class="fas fa-trash"></i> 删除</button>
            </div>
        </div>
    `).join('');
}

function showCreatePriceListModal() {
    document.getElementById('modal-title').textContent = '新建价目表';
    document.getElementById('modal-body').innerHTML = `
        <div class="form-group">
            <label>名称</label>
            <input type="text" id="pl-name" placeholder="输入价目表名称">
        </div>
        <div class="form-group">
            <label>描述</label>
            <textarea id="pl-description" rows="3" placeholder="输入描述信息"></textarea>
        </div>
        <div style="text-align:right;margin-top:16px">
            <button onclick="closeModal()" style="padding:8px 20px;border:1px solid var(--border);background:white;border-radius:6px;cursor:pointer;margin-right:10px">取消</button>
            <button onclick="createPriceList()" style="padding:8px 20px;background:var(--primary);color:white;border:none;border-radius:6px;cursor:pointer;font-weight:600">创建</button>
        </div>
    `;
    document.getElementById('modal-overlay').classList.remove('hidden');
}

async function createPriceList() {
    const name = document.getElementById('pl-name').value.trim();
    const description = document.getElementById('pl-description').value.trim();
    if (!name) { showToast('请输入名称', 'error'); return; }

    try {
        await apiFetch('/api/price-lists', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name, description })
        });
        closeModal();
        loadPriceLists();
        showToast('创建成功', 'success');
    } catch (error) {
        showToast('创建失败', 'error');
    }
}

async function deletePriceList(id) {
    if (!confirm('确定删除此价目表？')) return;
    try {
        await apiFetch(`/api/price-lists/${id}`, { method: 'DELETE' });
        loadPriceLists();
        showToast('已删除', 'success');
    } catch (error) {
        showToast('删除失败', 'error');
    }
}

async function viewPriceList(id) {
    try {
        const data = await apiFetch(`/api/price-lists/${id}`);
        const list = data.list || {};
        const items = data.items || [];

        document.getElementById('modal-title').textContent = list.name || '价目表详情';
        let tableHtml = '<table class="data-table" style="font-size:12px"><thead><tr><th>材料名称</th><th>规格</th><th>单位</th><th>不含税价</th><th>含税价</th><th>地区</th></tr></thead><tbody>';
        if (items.length === 0) {
            tableHtml += '<tr><td colspan="6" class="empty-state">暂无数据</td></tr>';
        } else {
            items.forEach(item => {
                tableHtml += `<tr>
                    <td>${item.material_name || '--'}</td>
                    <td>${item.specification || '--'}</td>
                    <td>${item.unit || '--'}</td>
                    <td class="price-cell">${formatNumber(item.unit_price)}</td>
                    <td class="price-cell">${formatNumber(item.unit_price_with_tax)}</td>
                    <td>${item.city_name || '--'}</td>
                </tr>`;
            });
        }
        tableHtml += '</tbody></table>';
        document.getElementById('modal-body').innerHTML = tableHtml;
        document.getElementById('modal-overlay').classList.remove('hidden');
    } catch (error) {
        showToast('加载失败', 'error');
    }
}

function exportPriceList(id) {
    showToast('正在导出...', 'info');
    window.open(`/api/export?price_list_id=${id}`, '_blank');
}

// 手动导入
function handleFileSelect(input) {
    const file = input.files[0];
    if (file) {
        APP.selectedFile = file;
        const zone = document.getElementById('upload-zone');
        zone.innerHTML = `
            <i class="fas fa-file-alt upload-icon" style="color:var(--success)"></i>
            <p class="upload-text">${file.name}</p>
            <p class="upload-hint">${(file.size / 1024).toFixed(1)} KB</p>
            <input type="file" id="import-file-input" class="file-input" accept=".xls,.xlsx,.pdf" onchange="handleFileSelect(this)">
        `;
        document.getElementById('import-btn').disabled = false;
    }
}

// 拖拽上传
document.addEventListener('DOMContentLoaded', () => {
    const zone = document.getElementById('upload-zone');
    if (zone) {
        zone.addEventListener('dragover', (e) => {
            e.preventDefault();
            zone.classList.add('dragover');
        });
        zone.addEventListener('dragleave', () => {
            zone.classList.remove('dragover');
        });
        zone.addEventListener('drop', (e) => {
            e.preventDefault();
            zone.classList.remove('dragover');
            const file = e.dataTransfer.files[0];
            if (file) {
                APP.selectedFile = file;
                zone.innerHTML = `
                    <i class="fas fa-file-alt upload-icon" style="color:var(--success)"></i>
                    <p class="upload-text">${file.name}</p>
                    <p class="upload-hint">${(file.size / 1024).toFixed(1)} KB</p>
                    <input type="file" id="import-file-input" class="file-input" accept=".xls,.xlsx,.pdf" onchange="handleFileSelect(this)">
                `;
                document.getElementById('import-btn').disabled = false;
            }
        });
    }
});

async function performImport() {
    const cityId = document.getElementById('import-city').value;
    const issueDate = document.getElementById('import-date').value;
    const issueNumber = document.getElementById('import-number').value.trim();
    const resultDiv = document.getElementById('import-result');

    if (!APP.selectedFile) { showToast('请选择文件', 'error'); return; }
    if (!cityId) { showToast('请选择目标市州', 'error'); return; }
    if (!issueDate) { showToast('请选择期刊日期', 'error'); return; }

    const formData = new FormData();
    formData.append('file', APP.selectedFile);
    formData.append('city_id', cityId);
    formData.append('issue_date', issueDate);
    formData.append('issue_number', issueNumber);

    resultDiv.innerHTML = '<div class="spinner"></div> 正在导入...';
    resultDiv.className = 'import-result';

    try {
        const data = await apiFetch('/api/import', {
            method: 'POST',
            body: formData
        });
        resultDiv.className = 'import-result success';
        resultDiv.innerHTML = `<i class="fas fa-check-circle"></i> 导入成功！共导入 ${formatInt(data.imported_count || 0)} 条记录`;
        APP.selectedFile = null;
    } catch (error) {
        resultDiv.className = 'import-result error';
        resultDiv.innerHTML = `<i class="fas fa-exclamation-circle"></i> 导入失败：${error.message || '请检查文件格式'}`;
    }
}

// 导出数据
function performExport() {
    const keyword = document.getElementById('export-keyword').value.trim();
    const cityId = document.getElementById('export-city').value;
    let url = '/api/export?';
    if (keyword) url += `keyword=${encodeURIComponent(keyword)}&`;
    if (cityId) url += `city_id=${cityId}`;
    window.open(url, '_blank');
    showToast('正在导出，请稍候...', 'info');
}

// ==================== 模态框 ====================
function closeModal() {
    document.getElementById('modal-overlay').classList.add('hidden');
}

// ==================== 初始化 ====================
document.addEventListener('DOMContentLoaded', () => {
    // 初始化路由
    router.init();

    // 搜索框回车事件
    document.getElementById('search-input')?.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') performSearch();
    });

    // 初始化比价页材料列表
    renderSelectedMaterials();
});
