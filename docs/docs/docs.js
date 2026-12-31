'use strict';
// The language chosen in the documentation is also that of the test page; see lang.js.
document.getElementById('language').addEventListener('click', e => localStorage.setItem('nrforge-language', e.target.lang === 'en' ? 'en' : 'zh'));
