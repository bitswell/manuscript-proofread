(function () {
  'use strict';

  /* ----------------------------------------------------------
     Configuration
     ---------------------------------------------------------- */
  var __cfg = (typeof window !== 'undefined' && window.PROOFREAD_CONFIG) || {};
  var REPO_OWNER   = __cfg.owner   || '';
  var REPO_NAME    = __cfg.repo    || '';
  var REPO_BRANCH  = __cfg.branch  || 'main';
  var REVIEWS_PATH = __cfg.reviews_path || 'reviews';
  var API_BASE    = 'https://api.github.com';

  // PR metadata — populated from corrections.json meta block when present
  var prMeta = null; // { pr_number, repo_owner, repo_name, head_sha }

  /* ----------------------------------------------------------
     State
     ---------------------------------------------------------- */
  var corrections   = [];           // flat list from corrections.json
  var currentUser   = null;         // { login, name, avatar_url, token }
  var myReview      = { decisions: {}, comments: {} };
  var myReviewSha   = null;
  var allReviews    = {};           // { username: { decisions, comments } }
  var activeId      = null;         // currently open correction id
  var commentOpen   = false;
  var submitReviewModalOpen = false;

  /* ----------------------------------------------------------
     DOM refs — cached once
     ---------------------------------------------------------- */
  var $userInfo        = document.getElementById('userInfo');
  var $statTotal       = document.getElementById('statTotal');
  var $statApproved    = document.getElementById('statApproved');
  var $statRejected    = document.getElementById('statRejected');
  var $statPending     = document.getElementById('statPending');
  var $popover         = document.getElementById('reviewPopover');
  var $popoverBackdrop = document.getElementById('popoverBackdrop');
  var $popoverOriginal = document.getElementById('popoverOriginal');
  var $popoverCorrected= document.getElementById('popoverCorrected');
  var $popoverComment  = document.getElementById('popoverComment');
  var $popoverDivider  = document.querySelector('#reviewPopover .sticky-divider');
  var $popoverId       = document.getElementById('popoverId');
  var $popoverReviewers= document.getElementById('popoverReviewers');
  var $popoverActions  = document.getElementById('popoverActions');
  var $btnApprove      = document.getElementById('btnApprove');
  var $btnReject       = document.getElementById('btnReject');
  var $btnCommentToggle= document.getElementById('btnCommentToggle');
  var $popoverThread   = document.getElementById('popoverThread');
  var $popoverInputRow = document.getElementById('popoverInputRow');
  var $popoverTextarea = document.getElementById('popoverTextarea');
  var $btnSend         = document.getElementById('btnSend');
  var $loginModal      = document.getElementById('loginModal');
  var $tokenInput      = document.getElementById('tokenInput');
  var $btnSubmitToken  = document.getElementById('btnSubmitToken');
  var $btnSkipLogin    = document.getElementById('btnSkipLogin');
  var $loginError      = document.getElementById('loginError');
  var $toastContainer  = document.getElementById('toastContainer');

  /* ----------------------------------------------------------
     Init
     ---------------------------------------------------------- */
  function init() {
    loadCorrections().then(function () {
      updateSummary();
      updateTocBadges();
      // Configure device flow visibility based on prMeta
      if (!prMeta || !prMeta.oauth_proxy || !prMeta.client_id) {
        // No device flow config — hide device flow section, show PAT as primary
        var dfSection = document.getElementById('deviceFlowSection');
        if (dfSection) dfSection.style.display = 'none';
        var divider = document.getElementById('authDivider');
        if (divider) divider.style.display = 'none';
        // Make PAT section not collapsed
        var details = document.getElementById('patDetails');
        if (details) { details.open = true; details.style.display = 'contents'; }
      }
      // Restore session after corrections (and prMeta) are loaded so
      // renderLoggedIn() sees the correct prMeta value
      restoreSession();
    });
    bindCorrectionClicks();
    bindPopoverControls();
    bindSidebarScroll();
    bindBackToTop();
  }

  /* ----------------------------------------------------------
     Load corrections.json
     ---------------------------------------------------------- */
  function loadCorrections() {
    return fetch('corrections.json')
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (Array.isArray(data)) {
          // Old flat-array format
          corrections = data;
          prMeta = null;
        } else if (data && data.meta && Array.isArray(data.corrections)) {
          // New format with PR metadata
          corrections = data.corrections;
          prMeta = data.meta;
        } else {
          corrections = [];
          prMeta = null;
        }
      })
      .catch(function (e) { console.warn('Could not load corrections.json', e); });
  }

  /* ----------------------------------------------------------
     Auth
     ---------------------------------------------------------- */
  function restoreSession() {
    var saved = localStorage.getItem('gh_review_token');
    if (saved) {
      authenticateWithToken(saved, true);
    } else {
      renderLoggedOut();
      // Show login modal on first visit (no token stored)
      var seenPrompt = sessionStorage.getItem('seen_login_prompt');
      if (!seenPrompt) {
        sessionStorage.setItem('seen_login_prompt', '1');
        setTimeout(showLoginModal, 800);
      }
    }
  }

  function showLoginModal() {
    $loginModal.classList.remove('hidden');
    $loginError.style.display = 'none';
    $tokenInput.value = '';
    // Only auto-focus the token input when device flow is not available
    if (!prMeta || !prMeta.oauth_proxy || !prMeta.client_id) {
      setTimeout(function () { $tokenInput.focus(); }, 50);
    }
  }

  function hideLoginModal() {
    $loginModal.classList.add('hidden');
    resetDeviceFlowUI(); // stop polling if modal is closed
  }

  $btnSubmitToken.addEventListener('click', function () {
    var token = $tokenInput.value.trim();
    if (!token) {
      showLoginError('Please enter a token.');
      return;
    }
    $btnSubmitToken.disabled = true;
    $btnSubmitToken.textContent = 'Authenticating\u2026';
    authenticateWithToken(token, false);
  });

  $btnSkipLogin.addEventListener('click', function () {
    hideLoginModal();
    toast('Viewing in read-only mode', 'info');
  });

  $tokenInput.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') $btnSubmitToken.click();
  });

  function showLoginError(msg) {
    $loginError.textContent = msg;
    $loginError.style.display = 'block';
    $btnSubmitToken.disabled = false;
    $btnSubmitToken.textContent = 'Authenticate';
  }

  /* ----------------------------------------------------------
     Device Flow OAuth
     ---------------------------------------------------------- */
  var deviceFlowTimer = null;
  var deviceFlowInterval = 5; // seconds between polls

  function startDeviceFlow() {
    if (!prMeta || !prMeta.oauth_proxy || !prMeta.client_id) {
      showLoginError('Device flow not configured');
      return;
    }

    document.getElementById('btnStartDeviceFlow').disabled = true;
    document.getElementById('btnStartDeviceFlow').textContent = 'Starting...';

    // Step 1: Request device code via proxy
    fetch(prMeta.oauth_proxy + '/login/device/code', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        client_id: prMeta.client_id,
        scope: 'repo'
      })
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
      if (data.error) throw new Error(data.error_description || data.error);

      // Show the user code
      document.getElementById('deviceCode').textContent = data.user_code;
      document.getElementById('deviceFlowPending').classList.remove('hidden');
      document.getElementById('btnStartDeviceFlow').classList.add('hidden');

      deviceFlowInterval = data.interval || 5;

      // Auto-open GitHub in new tab
      window.open(data.verification_uri + '?user_code=' + data.user_code, '_blank');

      // Start polling for token
      pollForToken(data.device_code, data.expires_in);
    })
    .catch(function(err) {
      showLoginError('Device flow error: ' + err.message);
      document.getElementById('btnStartDeviceFlow').disabled = false;
      document.getElementById('btnStartDeviceFlow').textContent = 'Sign in with GitHub';
    });
  }

  function pollForToken(deviceCode, expiresIn) {
    var deadline = Date.now() + (expiresIn * 1000);
    var statusEl = document.getElementById('deviceFlowStatus');

    function poll() {
      if (Date.now() > deadline) {
        statusEl.textContent = 'Code expired. Please try again.';
        resetDeviceFlowUI();
        return;
      }

      fetch(prMeta.oauth_proxy + '/login/oauth/access_token', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client_id: prMeta.client_id,
          device_code: deviceCode,
          grant_type: 'urn:ietf:params:oauth:grant-type:device_code'
        })
      })
      .then(function(r) { return r.json(); })
      .then(function(data) {
        if (data.access_token) {
          // Success!
          statusEl.textContent = 'Authorized! Signing in...';
          authenticateWithToken(data.access_token, false);
          return;
        }

        if (data.error === 'authorization_pending') {
          // Keep polling
          deviceFlowTimer = setTimeout(poll, deviceFlowInterval * 1000);
          return;
        }

        if (data.error === 'slow_down') {
          deviceFlowInterval += 5;
          deviceFlowTimer = setTimeout(poll, deviceFlowInterval * 1000);
          return;
        }

        if (data.error === 'expired_token') {
          statusEl.textContent = 'Code expired. Please try again.';
          resetDeviceFlowUI();
          return;
        }

        // Other error
        statusEl.textContent = 'Error: ' + (data.error_description || data.error);
        resetDeviceFlowUI();
      })
      .catch(function(err) {
        statusEl.textContent = 'Network error. Retrying...';
        deviceFlowTimer = setTimeout(poll, deviceFlowInterval * 1000);
      });
    }

    deviceFlowTimer = setTimeout(poll, deviceFlowInterval * 1000);
  }

  function resetDeviceFlowUI() {
    if (deviceFlowTimer) clearTimeout(deviceFlowTimer);
    deviceFlowTimer = null;
    var btn = document.getElementById('btnStartDeviceFlow');
    if (!btn) return;
    btn.disabled = false;
    btn.textContent = 'Sign in with GitHub';
    btn.classList.remove('hidden');
    var pending = document.getElementById('deviceFlowPending');
    if (pending) pending.classList.add('hidden');
  }

  document.getElementById('btnStartDeviceFlow').addEventListener('click', startDeviceFlow);

  function authenticateWithToken(token, silent) {
    fetch(API_BASE + '/user', {
      headers: { 'Authorization': 'token ' + token }
    })
    .then(function (r) {
      if (!r.ok) throw new Error('Invalid token');
      return r.json();
    })
    .then(function (user) {
      currentUser = {
        login: user.login,
        name: user.name || user.login,
        avatar_url: user.avatar_url,
        token: token
      };
      localStorage.setItem('gh_review_token', token);
      hideLoginModal();
      renderLoggedIn();
      return loadMyReview();
    })
    .then(function () {
      return loadAllReviews();
    })
    .then(function () {
      updateSummary();
      updateTocBadges();
      updateAllCorrectionStyles();
      if (activeId) refreshPopover(activeId);
      if (!silent) toast('Welcome, ' + currentUser.name + '!', 'success');
    })
    .catch(function (e) {
      if (!silent) {
        showLoginError('Authentication failed. Check your token.');
      } else {
        localStorage.removeItem('gh_review_token');
        renderLoggedOut();
      }
    });
  }

  function logout() {
    localStorage.removeItem('gh_review_token');
    currentUser = null;
    myReview = { decisions: {}, comments: {} };
    myReviewSha = null;
    allReviews = {};
    renderLoggedOut();
    updateSummary();
    updateTocBadges();
    updateAllCorrectionStyles();
    if (activeId) refreshPopover(activeId);
    toast('Signed out', 'info');
  }

  function renderLoggedIn() {
    var submitBtn = prMeta
      ? '<button class="auth-btn auth-btn--submit" id="btnSubmitReview">&#x2713; Submit Review</button>'
      : '';
    $userInfo.innerHTML =
      submitBtn +
      '<img class="auth-avatar" src="' + escHtml(currentUser.avatar_url) + '" alt="' + escHtml(currentUser.login) + '">' +
      '<span class="auth-username">' + escHtml(currentUser.name) + '</span>' +
      '<button class="auth-btn auth-btn--logout" id="btnLogout">Sign out</button>';
    document.getElementById('btnLogout').addEventListener('click', logout);
    var submitEl = document.getElementById('btnSubmitReview');
    if (submitEl) submitEl.addEventListener('click', showSubmitReviewModal);
  }

  function renderLoggedOut() {
    $userInfo.innerHTML =
      '<button class="auth-btn auth-btn--login" id="btnLogin">Sign in with GitHub</button>';
    document.getElementById('btnLogin').addEventListener('click', showLoginModal);
  }

  /* ----------------------------------------------------------
     GitHub API helpers
     ---------------------------------------------------------- */
  function apiHeaders() {
    var h = { 'Accept': 'application/vnd.github.v3+json' };
    if (currentUser && currentUser.token) {
      h['Authorization'] = 'token ' + currentUser.token;
    }
    return h;
  }

  function loadMyReview() {
    if (!currentUser) return Promise.resolve();
    if (prMeta) {
      // PR mode: reviews come from loadPRComments(), called via loadAllReviews()
      return Promise.resolve();
    }
    // Legacy: JSON file storage
    var url = API_BASE + '/repos/' + REPO_OWNER + '/' + REPO_NAME +
              '/contents/' + REVIEWS_PATH + '/' + currentUser.login + '.json?ref=' + REPO_BRANCH;
    return fetch(url, { headers: apiHeaders() })
      .then(function (r) {
        if (r.status === 404) {
          myReview = { decisions: {}, comments: {} };
          myReviewSha = null;
          return;
        }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (data) {
        if (!data) return;
        myReviewSha = data.sha;
        var content = atob(data.content.replace(/\n/g, ''));
        myReview = JSON.parse(content);
        if (!myReview.decisions) myReview.decisions = {};
        if (!myReview.comments)  myReview.comments  = {};
      })
      .catch(function (e) {
        console.warn('Could not load my review', e);
        myReview = { decisions: {}, comments: {} };
        myReviewSha = null;
      });
  }

  function saveMyReview() {
    if (!currentUser) { showLoginModal(); return Promise.resolve(false); }
    if (prMeta) {
      // PR mode: saves happen per-decision via postPRComment; nothing to do here
      return Promise.resolve(true);
    }
    // Legacy: JSON file storage
    var content = btoa(unescape(encodeURIComponent(JSON.stringify(myReview, null, 2))));
    var body = {
      message: 'Review update by ' + currentUser.login,
      content: content,
      branch: REPO_BRANCH
    };
    if (myReviewSha) body.sha = myReviewSha;

    var url = API_BASE + '/repos/' + REPO_OWNER + '/' + REPO_NAME +
              '/contents/' + REVIEWS_PATH + '/' + currentUser.login + '.json';
    return fetch(url, {
      method: 'PUT',
      headers: Object.assign({}, apiHeaders(), { 'Content-Type': 'application/json' }),
      body: JSON.stringify(body)
    })
    .then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(d.message || 'HTTP ' + r.status); });
      return r.json();
    })
    .then(function (data) {
      myReviewSha = data.content.sha;
      allReviews[currentUser.login] = JSON.parse(JSON.stringify(myReview));
      return true;
    })
    .catch(function (e) {
      console.error('Save failed', e);
      toast('Failed to save: ' + e.message, 'error');
      return false;
    });
  }

  function loadAllReviews() {
    if (prMeta) {
      return loadPRComments();
    }
    // Legacy: JSON file storage
    var url = API_BASE + '/repos/' + REPO_OWNER + '/' + REPO_NAME +
              '/contents/' + REVIEWS_PATH + '?ref=' + REPO_BRANCH;
    return fetch(url, { headers: apiHeaders() })
      .then(function (r) {
        if (r.status === 404) { allReviews = {}; return []; }
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (files) {
        if (!Array.isArray(files)) { allReviews = {}; return; }
        var promises = files
          .filter(function (f) { return f.name.endsWith('.json'); })
          .map(function (f) {
            var username = f.name.replace('.json', '');
            if (currentUser && username === currentUser.login) {
              allReviews[username] = JSON.parse(JSON.stringify(myReview));
              return Promise.resolve();
            }
            return fetch(f.url, { headers: apiHeaders() })
              .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
              .then(function (data) {
                var text = atob(data.content.replace(/\n/g, ''));
                allReviews[username] = JSON.parse(text);
              })
              .catch(function () {});
          });
        return Promise.all(promises);
      })
      .catch(function (e) { console.warn('Could not load all reviews', e); });
  }

  /* ----------------------------------------------------------
     PR review comments API
     ---------------------------------------------------------- */
  function loadPRComments() {
    if (!prMeta) return Promise.resolve();
    var owner = prMeta.repo_owner;
    var repo  = prMeta.repo_name;
    var pr    = prMeta.pr_number;

    // Fetch up to 100 comments (paginated — enough for this PR's scope)
    var url = API_BASE + '/repos/' + owner + '/' + repo + '/pulls/' + pr + '/comments?per_page=100';
    return fetch(url, { headers: apiHeaders() })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.json();
      })
      .then(function (comments) {
        if (!Array.isArray(comments)) return;
        allReviews = {};
        // Pattern: <!-- REVIEW:TYPE:ID -->
        var tagRe = /<!--\s*REVIEW:(APPROVED|REJECTED|COMMENT):([^\s>]+)\s*-->/i;
        comments.forEach(function (c) {
          var username = c.user && c.user.login;
          if (!username) return;
          var match = c.body && c.body.match(tagRe);
          if (!match) return;
          var type = match[1].toUpperCase();
          var corrId = match[2];
          if (!allReviews[username]) {
            allReviews[username] = { decisions: {}, comments: {} };
          }
          if (type === 'APPROVED') {
            allReviews[username].decisions[corrId] = 'approved';
          } else if (type === 'REJECTED') {
            allReviews[username].decisions[corrId] = 'rejected';
          } else if (type === 'COMMENT') {
            // Extract the human-readable part after the HTML tag line
            var bodyLines = c.body.split('\n');
            var textLines = bodyLines.filter(function (l) { return !l.match(/<!--.*-->/); });
            var text = textLines.join('\n').replace(/^\uD83D\uDCAC\s*/, '').trim();
            if (!allReviews[username].comments[corrId]) {
              allReviews[username].comments[corrId] = [];
            }
            allReviews[username].comments[corrId].push({
              text: text,
              timestamp: c.created_at,
              username: username
            });
          }
        });
        // Sync myReview from parsed data
        if (currentUser && allReviews[currentUser.login]) {
          myReview = allReviews[currentUser.login];
        } else {
          myReview = { decisions: {}, comments: {} };
        }
      })
      .catch(function (e) {
        console.warn('Could not load PR comments', e);
        allReviews = {};
      });
  }

  function postPRComment(corrId, type, bodyText) {
    if (!prMeta || !currentUser) return Promise.resolve(false);
    var owner = prMeta.repo_owner;
    var repo  = prMeta.repo_name;
    var pr    = prMeta.pr_number;
    var sha   = prMeta.head_sha;

    // Find the correction to get path and line
    var corr = corrections.find(function (c) { return c.id === corrId; });
    if (!corr || !corr.path || !corr.line) {
      console.warn('PR comment: missing path/line for', corrId);
      return Promise.resolve(false);
    }

    var tag = '<!-- REVIEW:' + type + ':' + corrId + ' -->';
    var body = tag + '\n' + bodyText;

    var url = API_BASE + '/repos/' + owner + '/' + repo + '/pulls/' + pr + '/comments';
    return fetch(url, {
      method: 'POST',
      headers: Object.assign({}, apiHeaders(), { 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        body: body,
        commit_id: sha,
        path: corr.path,
        line: corr.line,
        side: 'RIGHT'
      })
    })
    .then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(d.message || 'HTTP ' + r.status); });
      return r.json();
    })
    .then(function () { return true; })
    .catch(function (e) {
      console.error('PR comment post failed', e);
      toast('Failed to post comment: ' + e.message, 'error');
      return false;
    });
  }

  function submitPRReview(event, summary) {
    if (!prMeta || !currentUser) return Promise.resolve(false);
    var owner = prMeta.repo_owner;
    var repo  = prMeta.repo_name;
    var pr    = prMeta.pr_number;
    var sha   = prMeta.head_sha;

    var url = API_BASE + '/repos/' + owner + '/' + repo + '/pulls/' + pr + '/reviews';
    return fetch(url, {
      method: 'POST',
      headers: Object.assign({}, apiHeaders(), { 'Content-Type': 'application/json' }),
      body: JSON.stringify({
        commit_id: sha,
        body: summary,
        event: event
      })
    })
    .then(function (r) {
      if (!r.ok) return r.json().then(function (d) { throw new Error(d.message || 'HTTP ' + r.status); });
      return r.json();
    })
    .then(function () { return true; })
    .catch(function (e) {
      console.error('PR review submit failed', e);
      toast('Failed to submit review: ' + e.message, 'error');
      return false;
    });
  }

  /* ----------------------------------------------------------
     Submit Review modal
     ---------------------------------------------------------- */
  function showSubmitReviewModal() {
    if (!currentUser || !prMeta) return;

    // Count approved/rejected for summary
    var approved = 0, rejected = 0;
    Object.values(myReview.decisions || {}).forEach(function (d) {
      if (d === 'approved') approved++;
      else if (d === 'rejected') rejected++;
    });

    // Build modal HTML
    var existing = document.getElementById('submitReviewModal');
    if (existing) existing.remove();

    var modal = document.createElement('div');
    modal.className = 'modal-overlay';
    modal.id = 'submitReviewModal';
    modal.innerHTML =
      '<div class="modal">' +
        '<h2>Submit PR Review</h2>' +
        '<p>You have approved <strong>' + approved + '</strong> and rejected <strong>' + rejected + '</strong> correction(s).</p>' +
        '<label for="reviewSummaryInput">Summary comment</label>' +
        '<textarea id="reviewSummaryInput" rows="4" placeholder="Leave a review summary&#x2026;" style="width:100%;box-sizing:border-box;font-family:inherit;font-size:0.95em;padding:8px;border:1px solid #ccc;border-radius:4px;resize:vertical;margin-bottom:12px;"></textarea>' +
        '<div style="display:flex;gap:8px;flex-wrap:wrap;">' +
          '<button class="btn-primary" id="btnSubmitApprove">Approve All</button>' +
          '<button class="btn-primary" style="background:#c0392b;" id="btnSubmitRequestChanges">Request Changes</button>' +
          '<button class="btn-secondary" id="btnSubmitComment">Comment Only</button>' +
        '</div>' +
        '<button class="btn-secondary" id="btnCancelSubmitReview" style="margin-top:8px;">Cancel</button>' +
      '</div>';
    document.body.appendChild(modal);

    document.getElementById('btnCancelSubmitReview').addEventListener('click', function () {
      modal.remove();
    });

    function doSubmit(event) {
      var summary = document.getElementById('reviewSummaryInput').value.trim();
      if (!summary) {
        // Build auto-summary
        var parts = [];
        if (approved > 0) parts.push(approved + ' correction(s) approved');
        if (rejected > 0) parts.push(rejected + ' correction(s) rejected');
        summary = parts.length ? parts.join(', ') + '.' : 'Review submitted.';
      }
      modal.remove();
      submitPRReview(event, summary).then(function (ok) {
        if (ok) toast('Review submitted to GitHub PR #' + prMeta.pr_number, 'success');
      });
    }

    document.getElementById('btnSubmitApprove').addEventListener('click', function () { doSubmit('APPROVE'); });
    document.getElementById('btnSubmitRequestChanges').addEventListener('click', function () { doSubmit('REQUEST_CHANGES'); });
    document.getElementById('btnSubmitComment').addEventListener('click', function () { doSubmit('COMMENT'); });
  }

  /* ----------------------------------------------------------
     Correction click handling
     ---------------------------------------------------------- */
  function bindCorrectionClicks() {
    // Use event delegation on the document — works for dynamically built content
    document.addEventListener('click', function (e) {
      var span = e.target.closest('.correction');
      if (span) {
        e.stopPropagation();
        var id = span.getAttribute('data-id');
        if (id) openPopover(id, span);
        return;
      }
      // Clicks outside popover close it
      if (!$popover.contains(e.target)) {
        closePopover();
      }
    });

    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closePopover();
    });

    // Keyboard activation on corrections: Enter or Space
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      var span = e.target.closest && e.target.closest('.correction');
      if (!span) return;
      e.preventDefault();
      var id = span.getAttribute('data-id');
      if (id) openPopover(id, span);
    });
  }

  /* ----------------------------------------------------------
     Popover
     ---------------------------------------------------------- */
  function openPopover(id, anchorEl) {
    activeId = id;
    commentOpen = false;

    var corr = corrections.find(function (c) { return c.id === id; });

    // Fill in correction info
    $popoverOriginal.textContent  = corr ? corr.original  : '???';
    $popoverCorrected.textContent = corr ? corr.corrected : '???';
    // Format comment; hide the element (and divider) when empty
    var commentText = corr ? (corr.comment || '') : '';
    $popoverComment.textContent = commentText;
    $popoverComment.hidden = !commentText;
    if ($popoverDivider) $popoverDivider.hidden = !commentText;

    // Format header ID as "CH 1 · LINE 4" (debug title = raw id)
    if (corr && corr.chapter && corr.line) {
      var chNum = parseInt(corr.chapter.split('-')[0], 10) || corr.chapter;
      $popoverId.textContent = 'CH\u00a0' + chNum + '\u00a0\u00b7\u00a0LINE\u00a0' + corr.line;
    } else {
      $popoverId.textContent = id;
    }
    $popoverId.title = id;

    refreshReviewerPills(id);
    refreshDecisionButtons(id);
    refreshThread(id);

    // Reset input row; buttons shown regardless of login (disabled when logged out)
    $popoverInputRow.hidden = true;
    $popoverTextarea.value  = '';
    commentOpen = false;
    $btnCommentToggle.style.display = '';

    $popover.hidden          = false;
    $popoverBackdrop.hidden  = false;

    // Position the popover near the anchor element
    positionPopover(anchorEl);

    // Focus close button for accessibility
    document.getElementById('popoverClose').focus();
  }

  function refreshPopover(id) {
    if (activeId !== id) return;
    refreshReviewerPills(id);
    refreshDecisionButtons(id);
    refreshThread(id);
  }

  function closePopover() {
    if (!activeId) return;
    activeId    = null;
    commentOpen = false;
    $popover.hidden         = true;
    $popoverBackdrop.hidden = true;
    $popoverInputRow.hidden = true;
  }

  function positionPopover(anchorEl) {
    var rect = anchorEl.getBoundingClientRect();
    var scrollTop  = window.scrollY || document.documentElement.scrollTop;
    var scrollLeft = window.scrollX || document.documentElement.scrollLeft;
    var vpW = window.innerWidth;
    var vpH = window.innerHeight;

    // Temporarily show to measure popover size
    $popover.style.visibility = 'hidden';
    $popover.style.left = '0px';
    $popover.style.top  = '0px';
    var pw = $popover.offsetWidth;
    var ph = $popover.offsetHeight;
    $popover.style.visibility = '';

    // Prefer below the anchor; flip up if not enough room
    var top, left;
    var gap = 10;
    if (rect.bottom + gap + ph <= vpH) {
      top = rect.bottom + scrollTop + gap;
    } else {
      top = rect.top + scrollTop - ph - gap;
    }

    // Horizontally: align left edge to anchor, clamp within viewport
    left = rect.left + scrollLeft;
    var rightEdge = left + pw;
    if (rightEdge > scrollLeft + vpW - 16) {
      left = scrollLeft + vpW - pw - 16;
    }
    if (left < scrollLeft + 16) left = scrollLeft + 16;

    $popover.style.top  = Math.round(top)  + 'px';
    $popover.style.left = Math.round(left) + 'px';
  }

  function refreshDecisionButtons(id) {
    var decision = myReview.decisions[id] || null;
    $btnApprove.classList.toggle('active', decision === 'approved');
    $btnReject.classList.toggle('active',  decision === 'rejected');
    $btnCommentToggle.classList.toggle('active', decision === 'deferred');

    var isLoggedIn = !!currentUser;
    $btnApprove.disabled = !isLoggedIn;
    $btnReject.disabled  = !isLoggedIn;
    $btnCommentToggle.disabled = !isLoggedIn;
    $btnApprove.title = isLoggedIn ? '' : 'Sign in to review';
    $btnReject.title  = isLoggedIn ? '' : 'Sign in to review';
    $btnCommentToggle.title = isLoggedIn ? '' : 'Sign in to review';
  }

  function refreshReviewerPills(id) {
    var pills = [];
    Object.keys(allReviews).forEach(function (username) {
      var r = allReviews[username];
      if (r && r.decisions && r.decisions[id]) {
        pills.push({ username: username, decision: r.decisions[id] });
      }
    });
    if (pills.length === 0) {
      $popoverReviewers.innerHTML = '';
      $popoverReviewers.hidden = true;
    } else {
      $popoverReviewers.hidden = false;
      $popoverReviewers.innerHTML = pills.map(function (p) {
        return '<span class="reviewer-pill reviewer-pill--' + p.decision + '">' +
               escHtml(p.username) + ': ' +
               (p.decision === 'approved' ? '&#x2713;' : '&#x2717;') +
               '</span>';
      }).join('');
    }
  }

  function refreshThread(id) {
    // Collect comments from all reviewers, sorted by timestamp
    var allComments = [];
    Object.keys(allReviews).forEach(function (username) {
      var r = allReviews[username];
      if (r && r.comments && r.comments[id]) {
        r.comments[id].forEach(function (c) {
          allComments.push({ username: username, text: c.text, timestamp: c.timestamp });
        });
      }
    });
    // Include own unsaved comments if allReviews doesn't have them yet
    if (currentUser && !allReviews[currentUser.login] && myReview.comments[id]) {
      myReview.comments[id].forEach(function (c) {
        allComments.push({ username: currentUser.login, text: c.text, timestamp: c.timestamp });
      });
    }
    allComments.sort(function (a, b) {
      return (a.timestamp || '').localeCompare(b.timestamp || '');
    });

    if (allComments.length === 0) {
      $popoverThread.innerHTML = '';
      return;
    }
    $popoverThread.innerHTML = allComments.map(function (c) {
      return '<div class="thread-bubble">' +
             '<div class="thread-author">' + escHtml(c.username) +
             '<span class="thread-time">' + escHtml(formatTime(c.timestamp)) + '</span></div>' +
             '<div class="thread-text">' + escHtml(c.text) + '</div>' +
             '</div>';
    }).join('');
    $popoverThread.scrollTop = $popoverThread.scrollHeight;
  }

  /* ----------------------------------------------------------
     Popover control bindings
     ---------------------------------------------------------- */
  function bindPopoverControls() {
    document.getElementById('popoverClose').addEventListener('click', closePopover);

    $btnApprove.addEventListener('click', function () {
      handleDecision('approved');
    });

    $btnReject.addEventListener('click', function () {
      handleDecision('rejected');
    });

    $btnCommentToggle.addEventListener('click', function () {
      handleDecision('deferred');
    });

    $btnSend.addEventListener('click', handleSendComment);

    $popoverTextarea.addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        handleSendComment();
      }
    });
  }

  /* ----------------------------------------------------------
     Decision handler
     ---------------------------------------------------------- */
  function handleDecision(decision) {
    if (!currentUser) { showLoginModal(); return; }
    if (!activeId) return;

    var id = activeId; // capture before async
    var corr = corrections.find(function (c) { return c.id === id; });

    // Toggle: clicking same decision again clears it (only affects local state;
    // in PR mode we still post the new state as the latest comment wins)
    var isToggleOff = myReview.decisions[id] === decision;
    if (isToggleOff) {
      delete myReview.decisions[id];
    } else {
      myReview.decisions[id] = decision;
    }

    // Sync allReviews for reviewer pills
    if (!allReviews[currentUser.login]) {
      allReviews[currentUser.login] = { decisions: {}, comments: {} };
    }
    allReviews[currentUser.login].decisions = Object.assign({}, myReview.decisions);

    refreshDecisionButtons(id);
    refreshReviewerPills(id);
    updateCorrectionStyle(id);
    updateSummary();
    updateTocBadges();

    if (prMeta && !isToggleOff && corr) {
      // Post a PR review comment
      var original  = corr.original  || '';
      var corrected = corr.corrected || '';
      var comment   = corr.comment   || '';
      var humanBody;
      if (decision === 'approved') {
        humanBody = '\u2705 **Approved**: ' + original + ' \u2192 ' + corrected + '\n\n' + comment;
      } else if (decision === 'rejected') {
        humanBody = '\u274C **Rejected**: ' + original + ' \u2192 ' + corrected + '\n\n' + comment;
      } else {
        humanBody = '\u23F3 **Deferred**: ' + original + ' \u2192 ' + corrected + '\n\n' + comment;
      }
      var type = decision === 'approved' ? 'APPROVED' : (decision === 'rejected' ? 'REJECTED' : 'DEFERRED');
      postPRComment(id, type, humanBody).then(function (ok) {
        if (ok) toast(decision === 'approved' ? 'Correction approved' : (decision === 'rejected' ? 'Correction rejected' : 'Marked for later'), 'success');
      });
    } else if (!prMeta) {
      saveMyReview().then(function (ok) {
        if (ok) toast(decision === 'approved' ? 'Correction approved' : (decision === 'rejected' ? 'Correction rejected' : 'Marked for later'), 'success');
      });
    } else if (isToggleOff) {
      toast('Decision cleared (local only)', 'info');
    }
  }

  /* ----------------------------------------------------------
     Comment handler
     ---------------------------------------------------------- */
  function handleSendComment() {
    if (!currentUser) { showLoginModal(); return; }
    if (!activeId) return;

    var text = $popoverTextarea.value.trim();
    if (!text) return;

    var id = activeId;

    if (!myReview.comments[id]) myReview.comments[id] = [];
    var comment = { text: text, timestamp: new Date().toISOString(), username: currentUser.login };
    myReview.comments[id].push(comment);

    // Sync allReviews for thread rendering
    if (!allReviews[currentUser.login]) {
      allReviews[currentUser.login] = { decisions: {}, comments: {} };
    }
    allReviews[currentUser.login].comments = JSON.parse(JSON.stringify(myReview.comments));

    // Optimistic UI
    var bubble = document.createElement('div');
    bubble.className = 'thread-bubble';
    bubble.innerHTML =
      '<div class="thread-author">' + escHtml(currentUser.login) +
      '<span class="thread-time">just now</span></div>' +
      '<div class="thread-text">' + escHtml(text) + '</div>';
    $popoverThread.appendChild(bubble);
    $popoverThread.scrollTop = $popoverThread.scrollHeight;

    $popoverTextarea.value = '';

    // Re-position since popover height changed
    var anchor = document.querySelector('.correction[data-id="' + id + '"]');
    if (anchor) positionPopover(anchor);

    if (prMeta) {
      var humanBody = '\uD83D\uDCAC ' + text;
      postPRComment(id, 'COMMENT', humanBody).then(function (ok) {
        if (ok) toast('Comment posted to PR', 'success');
      });
    } else {
      saveMyReview().then(function (ok) {
        if (ok) toast('Comment saved', 'success');
      });
    }
  }

  /* ----------------------------------------------------------
     Correction visual styles (approved tint / rejected dim)
     ---------------------------------------------------------- */
  function updateCorrectionStyle(id) {
    var el = document.querySelector('.correction[data-id="' + id + '"]');
    if (!el) return;
    var decision = myReview.decisions[id] || null;
    el.classList.toggle('correction--approved', decision === 'approved');
    el.classList.toggle('correction--rejected', decision === 'rejected');
    el.classList.remove('correction--approved', 'correction--rejected');
    if (decision === 'approved') el.classList.add('correction--approved');
    else if (decision === 'rejected') el.classList.add('correction--rejected');
  }

  function updateAllCorrectionStyles() {
    document.querySelectorAll('.correction[data-id]').forEach(function (el) {
      var id = el.getAttribute('data-id');
      var decision = myReview.decisions[id] || null;
      el.classList.remove('correction--approved', 'correction--rejected');
      if (decision === 'approved') el.classList.add('correction--approved');
      else if (decision === 'rejected') el.classList.add('correction--rejected');
    });
  }

  /* ----------------------------------------------------------
     Summary bar
     ---------------------------------------------------------- */
  function updateSummary() {
    var total    = corrections.length;
    var approved = 0;
    var rejected = 0;
    Object.values(myReview.decisions || {}).forEach(function (d) {
      if (d === 'approved') approved++;
      else if (d === 'rejected') rejected++;
    });
    var pending = total - approved - rejected;
    $statTotal.textContent    = total    || '–';
    $statApproved.textContent = approved;
    $statRejected.textContent = rejected;
    $statPending.textContent  = pending  > 0 ? pending : (total ? '0' : '–');
  }

  /* ----------------------------------------------------------
     TOC badge updates (approved/total per chapter)
     ---------------------------------------------------------- */
  function updateTocBadges() {
    // Build chapter correction lists
    var chapterMap = {};
    corrections.forEach(function (c) {
      if (!chapterMap[c.chapter]) chapterMap[c.chapter] = [];
      chapterMap[c.chapter].push(c);
    });

    document.querySelectorAll('.toc-item .correction-count').forEach(function (badge) {
      var tocItem = badge.closest('.toc-item');
      var href    = tocItem ? tocItem.getAttribute('href') : null;
      if (!href) return;
      var chapterId = href.replace('#', '');
      var corrs     = chapterMap[chapterId] || [];
      var total     = corrs.length;
      if (total === 0) return;

      var approved = 0;
      corrs.forEach(function (c) {
        if (myReview.decisions && myReview.decisions[c.id] === 'approved') approved++;
      });

      if (approved === total) {
        badge.textContent = approved + '/' + total;
        badge.classList.add('correction-count--done');
      } else {
        badge.textContent = approved > 0 ? (approved + '/' + total) : String(total);
        badge.classList.remove('correction-count--done');
      }
    });
  }

  /* ----------------------------------------------------------
     Sidebar scroll tracking
     ---------------------------------------------------------- */
  function bindSidebarScroll() {
    var chapters = document.querySelectorAll('.chapter');
    var tocItems = document.querySelectorAll('.toc-item');

    if (!chapters.length || !tocItems.length) return;

    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          var id = entry.target.id;
          tocItems.forEach(function (item) {
            var isActive = item.getAttribute('href') === '#' + id;
            item.style.borderLeftColor = isActive ? 'var(--red-ink)' : 'transparent';
            item.style.color = isActive ? '#f0e6d3' : '';
          });
        }
      });
    }, { rootMargin: '-20% 0px -70% 0px' });

    chapters.forEach(function (ch) { observer.observe(ch); });

    // Close sidebar on toc click on mobile
    tocItems.forEach(function (item) {
      item.addEventListener('click', function () {
        if (window.innerWidth <= 900) toggleSidebar();
      });
    });
  }

  /* ----------------------------------------------------------
     Back to top
     ---------------------------------------------------------- */
  function bindBackToTop() {
    var btn = document.getElementById('backToTop');
    window.addEventListener('scroll', function () {
      if (window.scrollY > 400) btn.classList.add('visible');
      else btn.classList.remove('visible');
    });
  }

  /* ----------------------------------------------------------
     Toast notifications
     ---------------------------------------------------------- */
  function toast(message, type) {
    var el = document.createElement('div');
    el.className = 'toast toast--' + (type || 'info');
    el.textContent = message;
    $toastContainer.appendChild(el);
    setTimeout(function () {
      el.style.opacity = '0';
      el.style.transition = 'opacity 0.3s';
      setTimeout(function () { el.remove(); }, 300);
    }, 3000);
  }

  /* ----------------------------------------------------------
     Utilities
     ---------------------------------------------------------- */
  function escHtml(str) {
    var d = document.createElement('div');
    d.textContent = String(str || '');
    return d.innerHTML;
  }

  function formatTime(iso) {
    if (!iso) return '';
    try {
      var d   = new Date(iso);
      var now = new Date();
      var diff = now - d;
      if (diff < 60000)   return 'just now';
      if (diff < 3600000) return Math.floor(diff / 60000) + 'm ago';
      if (diff < 86400000)return Math.floor(diff / 3600000) + 'h ago';
      return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
    } catch (e) { return ''; }
  }

  /* ----------------------------------------------------------
     Boot
     ---------------------------------------------------------- */
  init();

})();

/* ----------------------------------------------------------
   Mobile sidebar toggle (needs to be global for onclick attr)
   ---------------------------------------------------------- */
function toggleSidebar() {
  document.getElementById('sidebar').classList.toggle('open');
  document.querySelector('.sidebar-overlay').classList.toggle('active');
}
