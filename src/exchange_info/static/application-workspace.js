/* Existing forms stay mounted once: levels own the entry; scheduling has its own page. */
window.UniWayApplicationWorkspace = (() => {
  const selection = ['advisor', 'favorites', 'eligibility'];
  const documents = ['application-center', 'application-form', 'document-check', 'documents', 'writing-assistant'];
  const schedule = [['calendar','日曆'], ['deadlines','官方期限'], ['budget','預算'], ['scholarships','補助']];
  const results = [['survival-pack','落地生存包'], ['comeback-plan','落選復活計畫']];
  // Pages that belong together share one row of tabs; the side menu (member-space.js) lists the groups.
  const tabGroups = [
    schedule,
    [['favorites','收藏與比較'], ['advisor','推薦學校'], ['eligibility','資格與志願']],
    [['application-center','申請文件'], ['document-check','文件檢查'], ['documents','文件庫'], ['doc-review','專人健檢']],
    results,
  ];
  // Pages without a tab of their own stand under the tab they belong to.
  const tabOf = {'application-form':'application-center', 'writing-assistant':'document-check'};
  let root, activePage, mounted = null, validationFrame = 0, unfolded = false;
  function syncConditions() {
    const form = document.querySelector('#advisor-form');
    const eligibility = activePage === 'eligibility';
    const parent = document.querySelector(eligibility ? '#eligibility .eligibility-layout' : '#advisor .advisor-layout');
    if (form.parentElement !== parent) parent.prepend(form);
    form.dataset.mode = eligibility ? 'eligibility' : 'advisor';
    if (eligibility) document.querySelector('#advisor-qualification-fields').open = true;
    const period = document.querySelector('#application-period-fields');
    period.hidden = !eligibility; period.disabled = !eligibility;
    ['college','department','degree','academic-score','language-test'].forEach(id => {
      document.querySelector(`#advisor-${id}`).required = eligibility;
    });
    renderAdvisorAccessState();
    foldConditions(form);
  }
  // Conditions that are saved are one line above the recommendations; the form opens from 修改. It never closes over
  // something the student is typing, and a level of a plan (mount) always shows the form itself.
  function foldConditions(form) {
    const layout = document.querySelector('#advisor .advisor-layout'), profile = state.eligibilityProfile;
    const folded = activePage === 'advisor' && !mounted && !unfolded && !form.dataset.draftOwner && !!state.account && !!profile && window.UniWayFirstSteps.complete(profile);
    let line = layout.querySelector(':scope > .condition-line');
    if (folded) {
      const html = window.UniWayFirstSteps.summaryHtml('data-conditions-open');
      if (line?.conditions !== html) {
        line?.remove();
        layout.insertAdjacentHTML('afterbegin', html);
        line = layout.firstElementChild; line.conditions = html;
      }
    } else line?.remove();
    const opening = folded && !layout.classList.contains('is-folded');
    layout.classList.toggle('is-folded', folded);
    if (opening) showRecommendations();
  }
  /** The recommendations made from the saved conditions, without asking for a second press. */
  function showRecommendations({failed = false} = {}) {
    if (!document.querySelector('#advisor .advisor-layout.is-folded')) return;
    if (failed) {
      setAdvisorAssistantState('error');
      document.querySelector('#advisor-result-content').innerHTML = '<div class="advisor-error"><button type="button" class="secondary-button" data-retry-advisor>重新整理推薦</button></div>';
    } else if (state.advisorPlan && state.planningPlanProfileKey === planningProfileKey()) renderAdvisorResult(state.advisorPlan);
    else {
      if (state.planningRecommendationFailed) { state.planningRecommendationFailed = false; state.planningRecommendationKey = ''; } // coming back tries once more
      setAdvisorAssistantState('loading');
      document.querySelector('#advisor-result-content').replaceChildren();
      renderRecommendedMatches();
    }
  }
  function init() {
    const first = document.querySelector('#overview');
    if (!first || root) return;
    root = document.createElement('section'); root.id = 'application-workspace'; root.hidden = true;
    first.before(root);
    root.innerHTML = '<header class="application-tools-heading"><a href="#my-application"><i data-lucide="route" aria-hidden="true"></i>我的申請</a><nav aria-label="我的申請工具"></nav></header>';
    [...selection, ...documents, 'doc-review', 'overview', ...schedule.map(x=>x[0]), ...results.map(x=>x[0])].forEach(id => {
      const page = document.querySelector(`[data-university-page="${id}"]`);
      if (page) root.append(page);
    });
    const planning = document.querySelector('#planning-workspace');
    const details = document.createElement('details'); details.id='planning-deadline-settings'; details.className='journey-settings planning-deadline-settings';
    details.innerHTML='<summary>依官方期限預留準備天數<i data-lucide="calendar-range" aria-hidden="true"></i></summary>';
    planning.before(details); details.append(planning);
    planning.querySelector('#planning-title').textContent='依期限預留準備天數';
    const settings = document.querySelector('#application-context-panel');
    const keepOpen = () => { settings.dataset.keepOpen = 'true'; };
    settings.addEventListener('change', keepOpen, true);
    settings.querySelector('summary').addEventListener('click', keepOpen);
    for (const type of ['input', 'change']) document.querySelector('#advisor-form').addEventListener(type, () => { unfolded = true; });
    root.addEventListener('click', event => {
      if (!event.target.closest('[data-conditions-open]')) return;
      unfolded = true; render();
      const first = document.querySelector('#advisor-college');
      (first.uniwayGlide?.trigger || first).focus();
    });
    document.querySelector('#advisor-form').addEventListener('invalid', event => {
      for (let p=event.target.parentElement; p; p=p.parentElement) if (p.tagName==='DETAILS') p.open=true;
      if (!validationFrame) validationFrame=requestAnimationFrame(()=>{
        validationFrame=0;
        const field=document.querySelector('#advisor-form input:invalid, #advisor-form select:invalid');
        if (field) (field.uniwayGlide?.trigger || field).focus();
      });
    }, true);
    render();
  }
  function release() {
    if (!mounted) return;
    mounted.hidden=true; root.append(mounted); mounted=null;
  }
  function show(page) {
    release();
    const entering = page==='application-center' && activePage!==page;
    if (activePage!==page) unfolded = false;
    activePage=page; render();
    if (!entering) return;
    renderApplicationContextSummary({entering:true});
    void window.UniWayApplicationPath.adoptForDocuments();
  }
  function render() {
    if (!root) return;
    syncConditions();
    const current=tabOf[activePage]||activePage;
    const tabs=tabGroups.find(group=>group.some(([id])=>id===current));
    root.hidden=!!mounted || !tabs;
    const nav=root.querySelector('.application-tools-heading nav');
    nav.hidden=!tabs;
    if (nav.dataset.page!==activePage) {
      nav.dataset.page=activePage;
      nav.innerHTML=(tabs||[]).map(([id,label])=>`<a href="#${id}"${id===current?' aria-current="page"':''}>${label}</a>`).join('');
      initIcons();
    }
    document.querySelector('#application-schedule-details').hidden=document.querySelector('#journey-workspace').hidden;
    const legacy=document.querySelector('#planning-deadline-settings'), advanced=document.querySelector('#application-schedule-details');
    if (legacy.nextElementSibling!==advanced) advanced.before(legacy);
  }
  function mount(tool, host) {
    release();
    const page=tool.startsWith('application-form=')?'application-form':tool;
    if (![...selection,...documents].includes(page)) return false;
    mounted=root.querySelector(`[data-university-page="${page}"]`);
    if (!mounted) return false;
    activePage=page; host.append(mounted); mounted.hidden=false; render();
    if (page==='application-center') renderApplicationContextSummary({entering:true});
    if (page==='application-form') {
      state.activeApplicationTemplateId=decodeURIComponent(tool.slice('application-form='.length));
      const template=applicationTemplateById(state.activeApplicationTemplateId);
      if (template) renderApplicationFormPage(template);
      else { release(); host.textContent='找不到這份表格，請從「填表與列印」選擇可用的文件。'; return false; }
    }
    window.UniWayDocumentWorkbench?.route(page);
    return true;
  }
  function openDeadlineSettings() { const details=document.querySelector('#planning-deadline-settings'); if(details)details.open=true; }
  return {init, show, render, mount, release, openDeadlineSettings, showRecommendations};
})();
