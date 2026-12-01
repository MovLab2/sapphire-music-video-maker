// Music Video (Apps, and beside the chat): one video is one file, and this page is views of it.
//   Video:  the made video, big, with a strip of its shots to jump between.
//   Song, Look, Places, Shots: the file as a form, a part per tab. A shot is one row that opens; its results
//          show inside it: the still's drafts, the clip, what the checks flagged.
//   Code:   the file as text.
// Save, Make and going to or from Code all write the file first, so the server's copy is the only truth; the AI edits
// the same file through her tools, and a page that is behind is told so instead of overwriting her.
// The server (jobs.py) does the work; this page shows it and asks every few seconds how a job is doing.
// Everything that comes from a file or a model is escaped before it is set as HTML.
import { fetchWithTimeout, errWords } from '/static/shared/fetch.js';
import { showToast } from '/static/shared/toast.js';
import { saveUrl } from '/static/shared/download.js';

const API = '/api/plugin/musicvideo';
const st = { list: [], pictures: [], name: null, v: null, m: null, text: '', rev: '', dirty: false, tab: 'build', view: null, open: new Set(), flagged: false,
    setup: null, seen: {}, round: 0, busy: false, ticks: 0, edits: 0 };
let root = null, saving = null;

const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const slug = s => String(s ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 60);
const $ = sel => root?.querySelector(sel);
const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const jsonOpts = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });

async function call(path, opts = {}, ms = 60000) {
    const got = await fetchWithTimeout(API + path, opts, ms);
    if (got == null) throw new Error('You were signed out. Sign in and try again.');
    return got;
}
const say = (e, tone = 'error') => showToast(typeof e === 'string' ? e : errWords(e), tone);

function styles() {
    document.getElementById('mv-styles')?.remove();
    const s = document.createElement('style'); s.id = 'mv-styles';
    s.textContent = `
.mv-wrap { container-type:inline-size; }
.mv { display:flex; gap:20px; padding:16px 20px; align-items:flex-start; }
@container (max-width:760px) { .mv { flex-direction:column; align-items:stretch; } .mv-main { width:100%; } .mv-head .mv-row { flex-wrap:wrap; } .mv-side { position:static !important; width:100% !important; } .mv-side .mv-list { flex-direction:row !important; overflow-x:auto; } .mv-item { min-width:180px; } .mv-main, .mv-edit, .mv-res { min-width:0 !important; } }
.mv-side { width:230px; flex:none; display:flex; flex-direction:column; gap:8px; position:sticky; top:8px; }
.mv-main { flex:1; min-width:0; max-width:1240px; display:flex; flex-direction:column; gap:14px; }
.mv-item { padding:6px; border:1px solid var(--border,#333); border-radius:var(--radius-md,10px); cursor:pointer; display:flex; gap:9px; align-items:center; background:var(--bg-secondary,transparent); transition:border-color .15s, background .15s; }
.mv-item:hover { background:var(--bg-hover,rgba(255,255,255,.05)); }
.mv-item.on { border-color:var(--trim,#6aa); background:var(--bg-hover,rgba(255,255,255,.05)); }
.mv-item .mv-tn { width:64px; height:36px; border-radius:6px; flex:none; background:var(--bg-tertiary,#222) center/cover no-repeat; display:flex; align-items:center; justify-content:center; color:var(--text-muted,#999); }
.mv-item .mv-it { display:flex; flex-direction:column; min-width:0; gap:2px; }
.mv-item .mv-it b { font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mv-item .mv-it small { color:var(--text-muted,#999); font-size:11px; display:flex; align-items:center; gap:5px; }
.mv-dot { width:7px; height:7px; border-radius:50%; flex:none; }
.mv-card { border:1px solid var(--border,#333); border-radius:var(--radius-md,10px); padding:14px; display:flex; flex-direction:column; gap:10px; background:var(--bg-secondary,transparent); }
.mv-cardhead { display:flex; gap:10px; align-items:baseline; flex-wrap:wrap; }
.mv-cardhead > b { font-size:1.05em; }
.mv-row { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
.mv input[type=text], .mv input[type=number], .mv input[type=password], .mv select, .mv textarea { background:var(--input-bg,var(--bg,#111)); color:var(--text,#eee); border:1px solid var(--border,#333); border-radius:6px; padding:6px 8px; font:inherit; }
.mv input:focus, .mv select:focus, .mv textarea:focus { outline:none; border-color:var(--trim,#6aa); }
.mv textarea { width:100%; resize:vertical; box-sizing:border-box; line-height:1.45; }
.mv select { width:auto; max-width:100%; }
.mv .wide { flex:1; min-width:180px; }
.mv-f { display:flex; flex-direction:column; gap:4px; }
.mv-f > span { color:var(--text-muted,#999); font-size:12px; }
.mv-muted { color:var(--text-muted,#999); font-size:12px; }
.mv-warn { color:var(--warning,#e0a030); font-size:13px; white-space:pre-wrap; }
.mv-bad { color:var(--error,#ef5350); font-size:13px; white-space:pre-wrap; }
.mv-head { display:flex; flex-direction:column; gap:8px; }
.mv-title { font-size:1.45em; font-weight:700; margin-right:4px; }
.mv-pill { font-size:12px; padding:2px 9px; border-radius:999px; border:1px solid currentColor; white-space:nowrap; }
.mv-tabs { display:flex; gap:2px; border-bottom:1px solid var(--border,#333); overflow-x:auto; overflow-y:hidden; scrollbar-width:none; }
.mv .btn.mv-go { background:var(--trim,#4a9eff); border-color:var(--trim,#4a9eff); color:var(--text-on-accent,#fff); font-weight:600; }
.mv .btn.mv-go:hover { filter:brightness(1.1); }
.mv-checks { display:flex; flex-direction:column; gap:6px; margin-top:6px; max-height:320px; overflow-y:auto; }
.mv-tabs button { background:none; border:none; border-bottom:2px solid transparent; color:var(--text-muted,#999); padding:8px 14px; font:inherit; cursor:pointer; white-space:nowrap; margin-bottom:-1px; }
.mv-tabs button:hover { color:var(--text,#eee); }
.mv-tabs button.on { color:var(--text,#eee); border-bottom-color:var(--trim,#6aa); font-weight:600; }
.mv-tabs .mv-badge { font-size:11px; margin-left:5px; padding:0 6px; border-radius:999px; background:var(--bg-tertiary,#333); color:var(--text-muted,#aaa); }
.mv-tabs .mv-badge.warn { background:var(--warning,#e0a030); color:#000; }
.mv-bar { height:5px; border-radius:3px; background:var(--border,#333); overflow:hidden; }
.mv-bar > i { display:block; height:100%; background:var(--trim,#6aa); transition:width .4s; }
.mv-stage { display:grid; grid-template-columns:minmax(0,1fr) 260px; gap:16px; align-items:start; }
@container (max-width:980px) { .mv-stage { grid-template-columns:1fr; } }
.mv-player { width:100%; aspect-ratio:16/9; border-radius:var(--radius-md,10px); background:#000; display:block; }
.mv-empty { aspect-ratio:16/9; border-radius:var(--radius-md,10px); background:var(--bg-tertiary,#1a1a1a); display:flex; flex-direction:column; gap:8px; align-items:center; justify-content:center; text-align:center; padding:20px; color:var(--text-muted,#999); background-size:cover; background-position:center; }
.mv-aside { display:flex; flex-direction:column; gap:10px; }
.mv-aside img { width:100%; border-radius:8px; display:block; }
.mv-strip { display:flex; gap:8px; overflow-x:auto; padding-bottom:6px; }
.mv-frame { flex:none; width:150px; background:none; border:2px solid transparent; border-radius:8px; padding:0; cursor:pointer; color:inherit; text-align:left; font:inherit; }
.mv-frame:hover { border-color:var(--trim,#6aa); }
.mv-frame.flag { border-color:var(--warning,#e0a030); }
.mv-frame img, .mv-frame .mv-noimg { width:100%; aspect-ratio:16/9; object-fit:cover; border-radius:6px; display:block; background:var(--bg-tertiary,#222); }
.mv-frame small { display:block; padding:3px 4px; font-size:11px; color:var(--text-muted,#999); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mv-shots { display:flex; flex-direction:column; gap:8px; }
.mv-shots.flagged .mv-shot:not(.flag) { display:none; }
.mv-shot { border:1px solid var(--border,#333); border-radius:var(--radius-md,10px); background:var(--bg-secondary,transparent); }
.mv-shot.flag { border-color:var(--warning,#e0a030); }
.mv-shothead { display:flex; gap:12px; align-items:center; padding:8px; cursor:pointer; }
.mv-shothead:hover { background:var(--bg-hover,rgba(255,255,255,.04)); border-radius:var(--radius-md,10px); }
.mv-shotthumb { width:112px; aspect-ratio:16/9; flex:none; border-radius:6px; background:var(--bg-tertiary,#222); overflow:hidden; }
.mv-shotthumb img { width:100%; height:100%; object-fit:cover; display:block; }
.mv-shotsum { flex:1; min-width:0; display:flex; flex-direction:column; gap:3px; }
.mv-ell { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mv-chip { font-size:11px; padding:1px 7px; border-radius:999px; background:var(--bg-tertiary,#333); color:var(--text-muted,#bbb); }
.mv-shottools { display:flex; gap:2px; flex:none; }
.mv-ico { background:none; border:1px solid transparent; color:var(--text-muted,#999); border-radius:6px; padding:3px 7px; cursor:pointer; font:inherit; }
.mv-ico:hover { border-color:var(--border,#444); color:var(--text,#eee); }
.mv-caret { transition:transform .15s; display:inline-block; }
.mv-shot.open .mv-caret { transform:rotate(180deg); }
.mv-shotbody { display:none; gap:14px; padding:4px 12px 12px; flex-wrap:wrap; border-top:1px solid var(--border,#333); padding-top:12px; }
.mv-shot.open .mv-shotbody { display:flex; }
.mv-edit { flex:1.2; min-width:300px; display:flex; flex-direction:column; gap:8px; }
.mv-res { flex:1; min-width:260px; display:flex; flex-direction:column; gap:8px; }
.mv-drafts { display:flex; gap:6px; flex-wrap:wrap; }
.mv-drafts span { position:relative; display:inline-block; line-height:0; }
.mv-drafts a { position:absolute; right:4px; bottom:4px; line-height:1; padding:1px 4px; border-radius:4px; background:rgba(0,0,0,.6); color:#fff; text-decoration:none; font-size:12px; }
.mv-drafts img { height:84px; border-radius:6px; border:2px solid transparent; cursor:pointer; }
.mv-drafts img.on { border-color:var(--success,#4caf50); }
.mv-res video { width:100%; max-width:440px; border-radius:6px; background:#000; }
.mv-takes { display:grid; grid-template-columns:repeat(auto-fill,minmax(300px,1fr)); gap:8px; }
.mv-take { border:1px solid var(--border,#333); border-radius:8px; padding:10px; display:flex; flex-direction:column; gap:6px; }
.mv-take.on { border-color:var(--success,#4caf50); }
.mv-take audio { width:100%; height:34px; }
.mv-person { border:1px solid var(--border,#333); border-radius:8px; padding:12px; display:flex; gap:14px; flex-wrap:wrap; }
.mv-code { min-height:65vh; font-family:var(--font-mono,monospace); font-size:13px; white-space:pre; }
.mv-check { display:flex; gap:10px; align-items:baseline; padding:10px 0; border-top:1px solid var(--border,#333); flex-wrap:wrap; }
.mv-check:first-of-type { border-top:none; }
.mv-check > span:first-child { width:22px; flex:none; }
.mv-pics { display:flex; gap:10px; flex-wrap:wrap; }
.mv-pics figure { margin:0; text-align:center; font-size:12px; }
.mv-pics img { height:120px; border-radius:8px; display:block; }
.mv details > summary { cursor:pointer; }
.mv [role=button]:focus-visible, .mv-drafts img:focus-visible { outline:2px solid var(--trim,#6aa); outline-offset:2px; }`;
    document.head.append(s);
}

// ---- the file as a form's model -------------------------------------------------------------------------------

function toModel(d) {
    d = d || {};
    return {
        title: d.title ?? '', film: d.film ?? '', drafts: d.drafts, thumbnail: d.thumbnail || {},
        song: { style: '', lyrics: '', ...(d.song || {}) },
        cast: Object.entries(d.cast || {}).map(([name, c]) => ({ name, ...(c || {}) })),
        places: Object.entries(d.places || {}).map(([name, text]) => ({ name, text })),
        shots: (d.shots || []).map((s, i) => s && typeof s === 'object' ? { ...s, name: s.name || `s${String(i + 1).padStart(2, '0')}` } : null).filter(Boolean),
    };
}

function toData(m) {
    const cast = {}, places = {};
    for (const [what, list, out] of [['person', m.cast, cast], ['place', m.places, places]]) for (const row of list) {
        const key = String(row.name ?? '').trim();
        if (!key) throw new Error(`Give every ${what} a name (or remove the empty row).`);
        if (key in cast || key in places) throw new Error(`The name "${key}" is used twice.`);
        if (what === 'person') { const { name, ...rest } = row; out[key] = rest; } else out[key] = row.text;
    }
    return { title: m.title, song: m.song, film: m.film, drafts: m.drafts, cast, places, shots: m.shots, thumbnail: m.thumbnail };
}

const shotName = (s, i) => slug(s.name) || `s${String(i + 1).padStart(2, '0')}`;

function setPath(obj, path, value) {
    const keys = path.split('.'); let o = obj;
    for (const k of keys.slice(0, -1)) o = o[k] ?? (o[k] = {});
    if (value === undefined || value === '') delete o[keys.at(-1)]; else o[keys.at(-1)] = value;
}

// ---- what the server says about a shot -------------------------------------------------------------------------

const row = n => st.v?.shots?.[n] || { takes: [] };
const span = r => r.takes.length ? [Math.min(...r.takes.map(x => x.start)), Math.max(...r.takes.map(x => x.start + x.secs))] : null;
function cut(n) {                                  // where shot n sits in the video as made: [start, end], or null; stale when the plan has moved since
    const live = span(row(n)), made = st.v?.spans;
    if (!made) return { at: live, stale: false };
    const at = made[n] || null;
    return { at, stale: !at || !live || Math.abs(at[0] - live[0]) > 0.05 || Math.abs(at[1] - live[1]) > 0.05 };
}
const stillOf = r => (r.drafts || []).find(x => x.n === r.picked)?.url || '';
function flagged(r) {                                              // your own word settles it
    const notes = r.notes || [], mine = notes.find(x => x.by === 'person');
    return mine ? !mine.ok : !!(r.flags?.length || notes.some(x => x.ok === false));
}

// ---- drawing --------------------------------------------------------------------------------------------------

const TONE = { running: 'var(--warning,#e0a030)', queued: 'var(--warning,#e0a030)', failed: 'var(--error,#ef5350)', done: 'var(--success,#4caf50)' };
const VIEWS = [['video', 'Video'], ['song', 'Song'], ['look', 'Look'], ['places', 'Places'], ['shots', 'Shots']];

function drawList() {
    const el = $('.mv-list'); if (!el) return;
    const ready = st.setup ? st.setup.ready && st.setup.song_ready : null;
    const word = v => v.status === 'running' ? 'making' : v.status === 'queued' ? 'waiting' : v.status === 'failed' ? 'failed' : v.made ? (v.watched ? 'watched' : 'made') : 'not made';
    const tone = v => v.made && v.status !== 'running' && v.status !== 'failed' ? (v.watched ? TONE.done : 'var(--trim,#6aa)') : TONE[v.status] || 'var(--border,#555)';
    put(el, 'list', st.list.map(v => `<div class="mv-item${st.tab !== 'setup' && v.name === st.name ? ' on' : ''}" data-open="${esc(v.name)}" tabindex="0" role="button" title="${esc(v.title)}">
            <span class="mv-tn" style="${v.thumb ? `background-image:url('${esc(v.thumb)}')` : ''}">${v.thumb ? '' : '♪'}</span>
            <span class="mv-it"><b>${esc(v.title)}</b><small><span class="mv-dot" style="background:${tone(v)}"></span>${word(v)}</small></span></div>`).join('')
        || '<div class="mv-muted">No videos yet.</div>');
    put('.mv-setupitem', 'setupitem', `<div class="mv-item${st.tab === 'setup' ? ' on' : ''}" data-open="" tabindex="0" role="button"><span class="mv-tn">⚙</span>
        <span class="mv-it"><b>Setup</b><small><span class="mv-dot" style="background:${ready == null ? 'var(--border,#555)' : ready ? TONE.done : TONE.failed}"></span>${ready == null ? 'looking' : ready ? 'ready' : 'needs something'}</small></span></div>`);
}

function field(label, k, value, o = {}) {
    const v = esc(value ?? '');
    const input = o.area ? `<textarea data-k="${k}" rows="${o.area}" placeholder="${esc(o.ph || '')}">${v}</textarea>`
        : `<input type="${o.num ? 'number' : 'text'}" data-k="${k}"${o.num ? ' data-t="num" step="any"' : ''} value="${v}" placeholder="${esc(o.ph || '')}" class="${o.cls ?? 'wide'}"${o.list ? ` list="${o.list}"` : ''}${o.w ? ` style="width:${o.w}px"` : ''}>`;
    return `<label class="mv-f" title="${esc(o.tip || '')}" style="${o.area ? '' : o.cls === undefined ? 'flex:1;min-width:180px' : 'flex:none'}">${label ? `<span>${esc(label)}</span>` : ''}${input}</label>`;
}
const choice = (k, value, opts) => `<select data-k="${k}">${(value != null && value !== '' && !opts.some(([o]) => String(o) === String(value)) ? opts.concat([[value, `${value} (not found)`]]) : opts).map(([val, text]) => `<option value="${esc(val)}"${String(value ?? '') === String(val) ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>`;
const pickf = (label, html) => `<label class="mv-f" style="flex:none"><span>${esc(label)}</span>${html}</label>`;

function viewVideo() {
    return `<div class="mv-stage"><div class="mv-screen"></div><div class="mv-aside"></div></div>
    <div class="mv-card"><div class="mv-cardhead"><b>Shots</b><span class="mv-muted mv-striphint"></span></div><div class="mv-strip"></div></div>`;
}

function viewSong() {
    const m = st.m;
    return `<div class="mv-card"><div class="mv-cardhead"><b>Song</b></div>
        ${field('Title', 'title', m.title)}
        ${field('Style', 'song.style', m.song.style, { ph: 'Genre, tempo, the voice, the instruments', tip: 'What the music sounds like.' })}
        ${field('Lyrics', 'song.lyrics', m.song.lyrics, { area: 18, ph: '[Verse]\nThe words ...\n\n[Chorus]\n...' })}
        <div class="mv-row"><label title="Use a song you bring instead of having one made. The lyrics are then only used to time the shots."><input type="checkbox" data-k="song.file" data-t="bool"${m.song.file ? ' checked' : ''}> Use my own song</label>
            <input type="file" class="mv-songfile" accept="audio/*,.flac,.mp3,.wav,.m4a,.ogg"><span class="mv-muted mv-given"></span></div>
    </div>
    <div class="mv-songres"></div>`;
}

function viewLook() {
    const m = st.m, pics = [['', 'no picture (invented)']].concat(st.pictures.map(p => [p, p]));
    return `<div class="mv-card"><div class="mv-cardhead"><b>Film look</b><span class="mv-muted">added to every still</span></div>
        ${field('', 'film', m.film, { area: 2, ph: 'The light, the colours, the lens' })}</div>
    <div class="mv-card"><div class="mv-cardhead"><b>Cast</b><span class="mv-muted">The people in it. A picture keeps one face in every shot; two outfits of one person are two entries with the same picture. In a shot, write {name}.</span></div>
        ${m.cast.map((c, i) => `<div class="mv-person"><div class="mv-edit">
            <div class="mv-row">${field('Name', `cast.${i}.name`, c.name, { cls: '', w: 130 })}${pickf('Picture', choice(`cast.${i}.ref`, c.ref, pics))}
                <span style="flex:1"></span><button class="mv-ico" data-del="cast.${i}" title="Remove this person">✕</button></div>
            ${field('Who', `cast.${i}.who`, c.who, { ph: 'a grown woman in her late twenties, sapphire-blue eyes' })}
            ${field('Look', `cast.${i}.look`, c.look, { area: 2, ph: 'hair and wardrobe for this video' })}</div>
            <div class="mv-res" data-card="${esc(String(c.name ?? '').trim())}"></div></div>`).join('')}
        <div class="mv-row"><button class="btn" data-add="cast">+ Person</button></div></div>
    <div class="mv-card"><div class="mv-cardhead"><b>Pictures</b><span class="mv-muted">faces to draw from, shared by every video</span></div>
        <div class="mv-pics">${st.pictures.map(p => `<figure><img src="${API}/picture/${encodeURIComponent(p)}" alt=""><figcaption>${esc(p)} <a href="#" data-picdel="${esc(p)}" title="Remove this picture">✕</a></figcaption></figure>`).join('') || '<span class="mv-muted">None yet.</span>'}</div>
        <div class="mv-row"><input type="text" class="mv-picname" placeholder="name" style="width:120px"> <input type="file" class="mv-picfile" accept="image/*"></div></div>`;
}

function viewPlaces() {
    const m = st.m;
    return `<div class="mv-card"><div class="mv-cardhead"><b>Places</b><span class="mv-muted">A name for a sentence you would otherwise repeat. In a shot, write {name}.</span></div>
        ${m.places.map((p, i) => `<div class="mv-row" style="align-items:flex-end">${field('Name', `places.${i}.name`, p.name, { cls: '', w: 130 })}${field('What it is', `places.${i}.text`, p.text)}<button class="mv-ico" data-del="places.${i}" title="Remove">✕</button></div>`).join('') || '<span class="mv-muted">None yet.</span>'}
        <div class="mv-row"><button class="btn" data-add="places">+ Place</button></div></div>`;
}

const sum = s => [s.at ? `at ${s.at}` : '', s.frame || s.action || ''].filter(Boolean).join(' · ');

function viewShots() {
    const m = st.m, a = st.v.anchors || { sections: [], lines: [] }, names = m.shots.map(shotName);
    const nFlag = names.filter(n => flagged(row(n))).length;
    if (!nFlag) st.flagged = false;
    return `<datalist id="mv-at">${a.sections.concat(a.lines.map(l => l.split(/\s+/).slice(0, 4).join(' '))).map(x => `<option value="${esc(x)}">`).join('')}</datalist>
    <div class="mv-row"><span class="mv-muted" style="flex:1">In the order they appear; each runs until the next begins. "At" is a section, the first words of a line, or a time.</span>
        <span class="mv-flagctl"></span>
        <button class="btn" data-openall="1">Open all</button><button class="btn" data-openall="0">Close all</button></div>
    <div class="mv-shots${st.flagged && nFlag ? ' flagged' : ''}">${m.shots.map((s, i) => `<div class="mv-shot${st.open.has(names[i]) ? ' open' : ''}" data-row="${esc(names[i])}">
        <div class="mv-shothead" data-toggle="${esc(names[i])}" tabindex="0" role="button" aria-expanded="${st.open.has(names[i])}"><span class="mv-shotthumb" data-thumb="${esc(names[i])}"></span>
            <div class="mv-shotsum"><div class="mv-row" style="gap:6px"><b>${esc(s.name)}</b>${s.shot ? `<span class="mv-chip">${esc(s.shot)}</span>` : ''}${s.cutaway ? `<span class="mv-chip">cutaway ${esc(s.cutaway)} s</span>` : ''}${s.still ? `<span class="mv-chip">still of ${esc(s.still)}</span>` : ''}
                <span class="mv-muted" data-when="${esc(names[i])}"></span><span data-flagmark="${esc(names[i])}"></span></div>
                <div class="mv-muted mv-ell" data-sum="${i}">${esc(sum(s))}</div></div>
            <span class="mv-shottools"><button class="mv-ico" data-move="${i},-1" title="Earlier">↑</button><button class="mv-ico" data-move="${i},1" title="Later">↓</button><button class="mv-ico" data-del="shots.${i}" title="Remove">✕</button><span class="mv-ico mv-caret">▾</span></span></div>
        <div class="mv-shotbody"><div class="mv-edit">
            <div class="mv-row" style="align-items:flex-end">${field('Name', `shots.${i}.name`, s.name, { cls: '', w: 130 })}${field('At', `shots.${i}.at`, s.at, { cls: '', w: 170, list: 'mv-at' })}
                ${pickf('Shot', choice(`shots.${i}.shot`, s.shot, [['', 'auto'], ['close', 'close'], ['medium', 'medium'], ['full', 'full'], ['wide', 'wide'], ['scene', 'scene (nobody)']]))}
                ${field('Cutaway s', `shots.${i}.cutaway`, s.cutaway, { num: 1, cls: '', w: 70, tip: 'Seconds (2 to 10). The shot is laid over the one running underneath.' })}</div>
            ${field('Frame: what the picture shows before anything moves', `shots.${i}.frame`, s.frame, { area: 3 })}
            ${field('Action: what happens', `shots.${i}.action`, s.action, { area: 2 })}
            <details${['still', 'hold', 'mute', 'singer', 'refs', 'reverse', 'camera'].some(k => s[k] !== undefined && s[k] !== '') ? ' open' : ''}><summary class="mv-muted">More</summary>
                <div class="mv-row" style="margin-top:8px;align-items:flex-end">${pickf('Reuse still of', choice(`shots.${i}.still`, s.still, [['', 'its own']].concat(names.filter((n, j) => j !== i && !m.shots[j].still).map(n => [n, n]))))}
                    ${field('Hold s', `shots.${i}.hold`, s.hold, { num: 1, cls: '', w: 70, tip: 'Seconds (3 to 60) one take may run before it starts again from the still.' })}
                    ${pickf('Sings', `<select data-k="shots.${i}.mute" data-t="tri"><option value="">by the words</option><option value="false"${s.mute === false ? ' selected' : ''}>yes</option><option value="true"${s.mute === true ? ' selected' : ''}>no (mute)</option></select>`)}
                    <label title="Off: draw this still without the reference pictures, for someone seen from behind."><input type="checkbox" data-k="shots.${i}.refs" data-t="notfalse"${s.refs === false ? '' : ' checked'}> her pictures</label>
                    <label><input type="checkbox" data-k="shots.${i}.reverse" data-t="bool"${s.reverse ? ' checked' : ''}> backwards</label></div>
                <div style="display:flex;flex-direction:column;gap:8px;margin-top:8px">${field('Singer (when several people are in frame)', `shots.${i}.singer`, s.singer)}${field('Camera (replaces "locked off")', `shots.${i}.camera`, s.camera)}</div></details></div>
            <div class="mv-res" data-shot="${esc(names[i])}"></div></div></div>`).join('')}</div>
    <div class="mv-row"><button class="btn" data-add="shots">+ Shot</button></div>`;
}

function scroller() {                              // the hosts scroll a pane of their own, not the document
    for (let el = root?.parentElement; el; el = el.parentElement) if (/(auto|scroll)/.test(getComputedStyle(el).overflowY)) return el;
    return document.scrollingElement;
}

function drawBody() {
    const el = $('.mv-body'); if (!el) return;
    const sc = scroller(), top = sc?.scrollTop; st.seen = {};
    if (st.tab === 'setup') { el.innerHTML = '<div class="mv-setup" style="display:flex;flex-direction:column;gap:14px"></div>'; drawSetup(); return; }
    if (st.tab === 'new') {
        el.innerHTML = `<div class="mv-card"><div class="mv-cardhead"><b>First time here?</b><span class="mv-muted">a 30-second test video that goes through every part in turn, 15 to 30 minutes; delete it when you are done</span></div>
            <div class="mv-row"><button class="btn mv-test"${st.writing ? ' disabled' : ''}>Make the test video</button></div></div>
            <div class="mv-card"><div class="mv-cardhead"><b>Say what it is about</b><span class="mv-muted">the AI writes the song and the shots for you to edit; it takes a minute</span></div>
            <textarea class="mv-newidea" rows="4" placeholder="Pink pop, a rooftop at dusk, about waiting for someone who is always late. Use the picture named sapphire."></textarea>
            <div class="mv-row"><input type="text" class="mv-newtitle wide" placeholder="Title (optional)"><button class="btn mv-go mv-newwrite"${st.writing ? ' disabled' : ''}>Write it for me</button><span class="mv-muted mv-newsay">${st.writing ? 'Writing ...' : ''}</span></div></div>
            <div class="mv-card"><div class="mv-cardhead"><b>Or bring one</b><span class="mv-muted">a .yaml or .zip exported from here, or a file the AI or someone else wrote</span></div>
            <div class="mv-row"><input type="file" class="mv-importfile" accept=".yaml,.yml,.zip,.txt"><span class="mv-muted mv-importsay"></span></div></div>
            <div class="mv-card"><div class="mv-cardhead"><b>Or start from nothing</b></div>
            <div class="mv-row"><button class="btn mv-newempty">Start with an empty file</button><span class="mv-muted">uses the title above</span></div></div>`;
        return;
    }
    if (!st.v) { el.innerHTML = '<div class="mv-muted">Pick a video on the left, or start a new one.</div>'; return; }
    if (st.tab === 'code' || !st.m) el.innerHTML = `<div class="mv-row"><span class="mv-muted" style="flex:1">The video as one file: this is what the AI writes, and what the other tabs show as a form.</span>
            <button class="btn" data-save="${API}/video/${esc(st.v.name)}/export|${esc(st.v.name)}.yaml">Export the file (.yaml)</button>
            <button class="btn" data-save="${API}/video/${esc(st.v.name)}/export?whole=1|${esc(st.v.name)}.zip" title="With the pictures it uses and a song you brought">Export to share (.zip)</button></div>
        <textarea class="mv-code" spellcheck="false"></textarea>`, $('.mv-code').value = st.draft ?? st.text;
    else el.innerHTML = { video: viewVideo, song: viewSong, look: viewLook, places: viewPlaces, shots: viewShots }[st.view]();
    drawResults();
    if (top != null && sc) sc.scrollTop = top;
}

function drawHead() {
    const el = $('.mv-head'); if (!el) return;
    if (!el.firstElementChild) el.innerHTML = '<div class="mv-headtop" style="display:flex;flex-direction:column;gap:8px"></div><div class="mv-headprog" style="display:flex;flex-direction:column;gap:8px"></div>';
    if (st.tab === 'setup' || st.tab === 'new' || !st.v) {
        put('.mv-headtop', 'head', st.tab === 'setup' ? '<span class="mv-title">Setup</span>' : st.tab === 'new' ? '<span class="mv-title">A new video</span>' : ''); put('.mv-headprog', 'prog', ''); return;
    }
    const v = st.v, s = v.state, run = s.status === 'running', wait = s.status === 'queued';
    const pct = s.total ? Math.round(100 * (s.done || 0) / s.total) : null;
    const pill = run ? ['making', TONE.running] : wait ? ['waiting', TONE.queued] : s.status === 'failed' ? ['failed', TONE.failed] : s.status === 'stopped' ? ['stopped', 'var(--text-muted,#999)']
        : s.made ? (s.watched ? ['watched', TONE.done] : ['made', 'var(--trim,#6aa)']) : ['not made', 'var(--text-muted,#999)'];
    const line = run ? (s.stage ? `Making ${esc(s.stage)}${s.total ? ` (${s.done || 0} of ${s.total})` : ''}` : 'Starting ...') : wait ? `Waiting its turn${v.waiting ? ` (${v.waiting} ahead)` : ''}`
        : s.status === 'done' && !s.made ? esc(s.text || '') : '';
    const nFlag = st.m ? st.m.shots.map(shotName).filter(n => flagged(row(n))).length : 0;
    // the buttons and tabs are drawn apart from the progress, which changes on every log line: a click or a focused button survives a poll
    put('.mv-headtop', 'head', `
        <div class="mv-row"><span class="mv-title">${esc(st.m?.title || v.name)}</span><span class="mv-pill" style="color:${pill[1]}">${pill[0]}</span>
            <span style="flex:1"></span>
            ${st.dirty ? '<a href="#" class="mv-theirs mv-muted" title="Throw away what you changed since the last save">Discard</a>' : ''}
            <button class="btn mv-save"${st.dirty ? '' : ' disabled'}>${st.dirty ? 'Save' : 'Saved'}</button>
            ${run || wait ? '<button class="btn mv-stop">Stop</button>' : `<button class="btn" data-make="stills" title="Draw every still and stop, for a look before the slow part.">Make stills</button>
            <button class="btn mv-go" data-make="video" title="Everything: the song, the stills, the video, the checks, the thumbnail. Only what changed is made again.">Make video</button>`}
            <button class="mv-ico mv-delete" title="Delete this video and everything made for it">🗑</button></div>
        ${s.status === 'failed' ? `<div class="mv-bad">It failed: ${esc(s.error || '')}</div>${/out of memory|CUDA|allocat/i.test(s.error || '') ? '<div class="mv-row"><button class="btn mv-free">Free the card</button><span class="mv-muted">ends a song model left running and asks ComfyUI to let go, then says how much is free</span></div>' : ''}` : ''}
        ${v.error ? `<div class="mv-warn">${esc(v.error)}</div>` : ''}
        ${v.filled?.length && !v.error ? `<details class="mv-muted"><summary>Left out, so a default is used (${v.filled.length})</summary>${v.filled.map(f => `<div>${esc(f)}</div>`).join('')}</details>` : ''}
        ${v.form_loses && st.tab === 'build' ? `<div class="mv-warn">${esc(v.form_loses)} Saving from these tabs drops it: edit on the Code tab to keep it.</div>` : ''}
        ${st.behind ? `<div class="mv-warn">The file was changed by someone else while you were editing (the AI, or another page). <a href="#" class="mv-theirs">Load theirs</a> (your unsaved changes are lost).</div>` : ''}
        ${s.made && s.rev && s.rev !== v.rev && !run ? '<div class="mv-warn">The file changed since the video was made. Make video brings it up to date: only what changed is made again.</div>' : ''}
        ${(s.makers || []).map(n => `<div class="mv-muted">${esc(n)}</div>`).join('')}${s.judge_note ? `<div class="mv-muted">${esc(s.judge_note)}</div>` : ''}
        <div class="mv-tabs">${st.m ? VIEWS.map(([k, label]) => `<button class="${st.tab === 'build' && st.view === k ? 'on' : ''}" data-view="${k}">${label}${k === 'shots' ? `<span class="mv-badge${nFlag ? ' warn' : ''}">${nFlag ? `${nFlag} ⚑` : st.m.shots.length}</span>` : ''}</button>`).join('') : ''}
            <button class="${st.tab === 'code' ? 'on' : ''}" data-view="code">Code</button></div>`);
    put('.mv-headprog', 'prog', `${line ? `<div class="mv-row"><span>${line}</span>${run && s.stage && s.text && s.text !== s.stage ? `<span class="mv-muted">${esc(s.text)}</span>` : ''}</div>` : ''}
        ${run ? `<div class="mv-bar"><i style="width:${pct ?? 100}%;${pct == null ? 'opacity:.4' : ''}"></i></div>` : ''}`);
}

function put(sel, key, html) {                  // set a part's HTML only when it changed, so a playing clip is not restarted every poll
    const el = typeof sel === 'string' ? $(sel) : sel; if (!el) return;
    if (st.seen[key] === html) return;
    st.seen[key] = html; el.innerHTML = html;
}

const draftsHtml = (who, d) => d?.drafts?.length ? `<div class="mv-drafts">${d.drafts.map(x => `<span><img src="${esc(x.url)}" class="${x.n === d.picked ? 'on' : ''}" data-pick="${esc(who)},${x.n}" tabindex="0" role="button" title="Draft ${x.n}${x.n === d.picked ? ' (in use)' : ': click to use it'}" loading="lazy"><a href="${esc(x.full)}" target="_blank" rel="noopener" title="Open draft ${x.n} at full size">⤢</a></span>`).join('')}</div>` : '';

function drawResults() {
    const v = st.v; if (!root || !v || st.tab !== 'build' || !st.m) return;
    const made = v.video, busy = ['running', 'queued'].includes(v.state.status), names = st.m.shots.map(shotName);
    // Video
    const checks = v.state.checks || [], looks = checks.filter(c => c.startsWith('LOOK'));
    put('.mv-screen', 'screen', made ? `<video class="mv-player" controls preload="metadata" src="${esc(made.url)}"${v.thumb ? ` poster="${esc(v.thumb)}"` : ''}></video>`
            : `<div class="mv-empty" style="${v.thumb ? `background-image:linear-gradient(rgba(0,0,0,.6),rgba(0,0,0,.6)),url('${esc(v.thumb)}')` : ''}"><b style="font-size:1.2em;color:var(--text,#eee)">Not made yet</b>
                <span>Make stills draws every picture for a look first. Make video does all of it; only what changed is made again.</span></div>`);
    put('.mv-aside', 'aside', `${made ? `
            <label class="mv-card" style="flex-direction:row;gap:8px;padding:10px;cursor:pointer" title="Nobody but a person can hear it, and no check sees everything."><input type="checkbox" class="mv-watched"${v.state.watched ? ' checked' : ''}> I watched the whole video</label>
            <div class="mv-row"><button class="btn" data-save="${esc(made.url)}|${esc(v.name)}.mp4">Download</button>${v.thumb ? `<button class="btn" data-save="${esc(v.thumb)}|${esc(v.name)}.jpg">Thumbnail</button>` : ''}</div>
            ${made.secs ? `<div class="mv-muted">${clock(made.secs)} long</div>` : ''}` : ''}
            ${v.thumb ? `<img src="${esc(v.thumb)}" alt="thumbnail" title="The thumbnail">` : ''}
            <button class="btn" data-save="${API}/video/${esc(v.name)}/export?whole=1|${esc(v.name)}.zip" title="The file, the pictures it uses and a song you brought: everything another Sapphire needs to make this video again. Import it from + New video.">Export to share (.zip)</button>
            ${checks.length ? `<details${looks.length ? ' open' : ''}><summary class="mv-muted">What the checks saw${looks.length ? ` (${looks.length} to look at)` : ''}</summary>
                <div class="mv-checks">${checks.map(c => `<div class="${c.startsWith('LOOK') ? 'mv-warn' : 'mv-muted'}">${esc(c.replace(/^LOOK: /, ''))}</div>`).join('')}</div></details>` : ''}`);
    put('.mv-striphint', 'striphint', made ? 'click one to play from there' : 'click one to open it');
    const order = names.map((n, i) => [n, i, made ? cut(n).at : span(row(n))]).sort((x, y) => (x[2]?.[0] ?? 1e9) - (y[2]?.[0] ?? 1e9) || x[1] - y[1]);
    put('.mv-strip', 'strip', order.map(([n, i, t]) => {
        const r = row(n), img = stillOf(r);
        return `<button class="mv-frame${flagged(r) ? ' flag' : ''}" ${made && t ? `data-seek="${t[0]}"` : `data-goto="${esc(n)}"`} title="${esc(st.m.shots[i].frame || n)}">
            ${img ? `<img src="${esc(img)}" alt="" loading="lazy">` : '<span class="mv-noimg"></span>'}<small>${t ? clock(t[0]) + ' · ' : ''}${esc(n)}</small></button>`;
    }).join('') || '<span class="mv-muted">No shots yet.</span>');
    // Song
    const used = v.song.takes.find(t => t.used)?.name, picked = v.song.picked || null;
    put('.mv-given', 'given', v.song.given ? 'A song of yours is here. <a href="#" class="mv-songdrop">Remove it</a>' : '');
    put('.mv-songres', 'song', v.song.takes.length ? `<div class="mv-card"><div class="mv-cardhead"><b>Takes</b><span class="mv-muted">The one whose words were heard best is used; pick another by ear and the video is made to it.</span></div>
        <div class="mv-takes">${v.song.takes.map((t, i) => { const on = (picked ?? used) === t.name; return `<div class="mv-take${on ? ' on' : ''}"><span class="mv-row"><label><input type="radio" name="mv-take" data-take="${esc(t.name)}"${on ? ' checked' : ''}> <b>Take ${i + 1}</b></label>
            <span class="mv-muted">${Math.round(100 * t.heard)}% of the words heard</span>${t.used ? '<span class="mv-chip">in use</span>' : ''}${picked === t.name && !t.used ? '<span class="mv-chip">picked, used next time it is made</span>' : ''}</span>
            <div class="mv-bar"><i style="width:${Math.round(100 * t.heard)}%"></i></div><audio controls preload="none" src="${esc(t.url)}"></audio></div>`; }).join('')}</div></div>` : '');
    // Look
    for (const el of root.querySelectorAll('[data-card]')) {
        const c = v.cards?.[el.dataset.card];
        put(el, 'card:' + el.dataset.card, c?.fig?.drafts?.length ? `<div class="mv-muted">Every still is drawn from these cards. Click a draft to use it.</div>${draftsHtml(`cast_${el.dataset.card}_fig`, c.fig)}${draftsHtml(`cast_${el.dataset.card}_face`, c.face)}` : '');
    }
    // Shots
    const nFlag = names.filter(n => flagged(row(n))).length;
    if (!nFlag) st.flagged = false;
    put('.mv-flagctl', 'flagctl', nFlag ? `<label class="mv-muted"><input type="checkbox" class="mv-onlyflag"${st.flagged ? ' checked' : ''}> only the ${nFlag} flagged</label>` : '');
    $('.mv-shots')?.classList.toggle('flagged', st.flagged);
    names.forEach((n, i) => {
        const r = row(n), t = span(r), bad = flagged(r);
        root.querySelector(`.mv-shot[data-row="${CSS.escape(n)}"]`)?.classList.toggle('flag', bad);
        const img = stillOf(r);
        put(`[data-thumb="${CSS.escape(n)}"]`, 'thumb:' + n, img ? `<img src="${esc(img)}" alt="" loading="lazy">` : '');
        put(`[data-when="${CSS.escape(n)}"]`, 'when:' + n, t ? `${clock(t[0])}–${clock(t[1])}${r.takes.length > 1 ? ` · ${r.takes.length} takes` : ''}` : '');
        put(`[data-flagmark="${CSS.escape(n)}"]`, 'mark:' + n, bad ? '<span class="mv-warn">⚑ flagged</span>' : (r.notes || []).some(x => x.ok) ? '<span class="mv-muted">👍</span>' : '');
    });
    for (const el of root.querySelectorAll('[data-shot]')) {
        const n = el.dataset.shot, r = row(n), c = cut(n), t = made && !c.stale ? c.at : null, notes = r.notes || [];
        put(el, 'shot:' + n, `${draftsHtml(r.src || n, r)}
            ${t ? `<video controls preload="none" poster="${esc(stillOf(r))}" src="${esc(made.url)}#t=${t[0].toFixed(2)},${t[1].toFixed(2)}"></video>` : made && c.stale && span(r) ? '<div class="mv-muted">The video is older than this shot\'s timing: Make video.</div>' : ''}
            ${(r.flags || []).map(f => `<div class="mv-warn">${esc(f)}</div>`).join('')}
            ${notes.map(note => `<div class="${note.ok ? 'mv-muted' : 'mv-warn'}">${note.ok ? '👍' : '👎'} ${note.by === 'person' ? 'You' : note.by === 'ai' ? 'The judge' : 'The AI'}${note.why ? ': ' + esc(note.why) : note.ok ? ': fine' : ': not fine'}</div>`).join('')}
            ${r.drafts?.length ? `<div class="mv-row">${t ? `<button class="btn" data-verdict="${esc(n)},1" title="This shot is fine">👍</button><button class="btn" data-verdict="${esc(n)},0" title="Not fine: say why, for whoever fixes it">👎</button>
                <button class="btn" data-redo="shots,${esc(n)}"${busy ? ' disabled' : ''} title="Film it again from the same picture. The same words change little: change the frame or action for a real difference.">Film again</button>` : ''}
                <button class="btn" data-redo="stills,${esc(r.src || n)}"${busy ? ' disabled' : ''} title="Draw this picture anew, then film from it.">Draw again</button></div>` : ''}`);
    }
}

// ---- setup -----------------------------------------------------------------------------------------------------

const COMFY_GET = 'https://www.comfy.org/download';

function drawSetup() {
    const el = $('.mv-setup'); if (!el) return;
    const c = st.setup;
    if (!c) { el.innerHTML = '<div class="mv-card"><div class="mv-muted">Looking ...</div></div>'; return; }
    const tick = ok => `<span>${ok ? '✅' : '⬜'}</span>`, running = c.downloading?.running;
    const files = k => c[k].own ? '' : `<div class="mv-muted">${c[k].files.map(f => f.have ? `✓ ${esc(f.folder)}/${esc(f.as || f.name)}${f.as && !f.as.endsWith(f.name) ? ' (yours, used as it is)' : ''}`
        : `· ${esc(f.folder)}/${esc(f.name)} (${f.gb} GB) <a href="${esc(f.url)}" target="_blank" rel="noopener">link</a>`).join('<br>')}</div>`;
    const get = (k, label) => c[k].can_download ? `<button class="btn" data-dl="${k}"${running ? ' disabled' : ''}>Download ${label} (${c[k].gb} GB)</button>` : '';
    const flows = kind => [['', 'Built in']].concat(c.makers.workflows.filter(w => w.kind === kind).map(w => [w.name, `${w.name} (${w.slots} picture input${w.slots === 1 ? '' : 's'})`]));
    const pick = (id, value, opts) => `<select data-set="${id}">${opts.map(([val, text]) => `<option value="${esc(val)}"${value === val ? ' selected' : ''}>${esc(text)}</option>`).join('')}</select>`;
    const comfyOk = c.comfy.ok && c.plugin.ok, needToken = !c.video.ok && !c.video.own && !c.token, envTodo = ['missing', 'stale', 'error'].includes(c.env?.state);
    const all = c.ready && c.song_ready;
    const typed = { rules: $('.mv-rules')?.value, token: $('.mv-token')?.value };     // what was typed and not saved yet survives the redraw
    el.innerHTML = `
    <div class="mv-card"><div class="mv-cardhead"><b>${all ? 'Ready' : 'Get set up'}</b><span class="mv-muted">${all ? 'Everything a video needs is here. Try the test video (step 4) first.' : 'Three steps. The first time it is about 70 GB of downloads; a model you have already is found and used, never fetched again.'}</span></div>
        ${c.card ? `<div class="${c.card.ok ? 'mv-muted' : 'mv-warn'}">${c.card.ok ? '🖥' : '⚠'} ${esc(c.card.words)}</div>` : ''}
        <div class="mv-check">${tick(comfyOk)}<div class="wide"><b>1. ComfyUI</b> <span class="mv-muted">draws the pictures and films the video</span>
            <div class="mv-muted">${esc(c.plugin.ok ? c.comfy.words : c.plugin.words)}</div>
            ${comfyOk ? '' : `<div>Don't have it yet? Install <a href="${COMFY_GET}" target="_blank" rel="noopener">ComfyUI Desktop</a> and start it. This page sees it by itself, in a few seconds. If it runs at another address, set it in Settings &gt; Plugins &gt; ComfyUI.</div>`}
            ${c.comfy.ok && !c.nodes.ok && c.nodes.words ? `<div class="mv-warn">${esc(c.nodes.words)}</div>` : ''}</div></div>
        <div class="mv-check">${tick(c.video.ok || c.video.own || c.token)}<div class="wide"><b>2. A Hugging Face token</b> <span class="mv-muted">only the video model asks for one</span>
            ${c.video.ok || c.video.own ? `<div class="mv-muted">Not needed: the video model is here.${c.token ? ' A token is saved.' : ' You may still save one, for the other LTX files.'}</div>` : c.token ? '<div class="mv-muted">A token is saved.</div>' : `
            <ol style="margin:4px 0 6px 18px;padding:0;line-height:1.6"><li>Make a free account at <a href="https://huggingface.co/join" target="_blank" rel="noopener">huggingface.co</a>.</li>
                <li>Open <a href="${esc(c.pages.video)}" target="_blank" rel="noopener">the video model's page</a> and press <b>Agree</b> to its licence.</li>
                <li>Make a token at <a href="https://huggingface.co/settings/tokens" target="_blank" rel="noopener">Settings &gt; Access Tokens</a> (type: Read) and paste it here.</li></ol>`}
            ${`<div class="mv-row"><input type="password" class="mv-token" placeholder="${c.token ? 'a token is saved (paste to replace it)' : 'hf_...'}" style="width:260px"> <button class="btn mv-tokensave">Save token</button></div>`}</div></div>
        <div class="mv-check">${tick(!c.todo.length && !envTodo)}<div class="wide"><b>3. Get everything</b> <span class="mv-muted">one button: it builds what the song model runs in and fetches every model, one after another</span>
            ${c.todo.length || envTodo ? `<div class="mv-muted">${[envTodo ? `the plugin's own environment (about ${c.env.gb} GB)` : ''].concat(c.todo.map(t => `${t.title} (${t.gb} GB)`)).filter(Boolean).join(' · ')}</div>
            <div class="mv-row"><button class="btn mv-go" data-dl="all"${running ? ' disabled' : ''}>Get everything (${c.todo_gb} GB)</button>${needToken && c.todo.some(t => t.what === 'video') ? '<span class="mv-muted">without a token it fetches the rest and leaves the video model for later</span>' : ''}</div>`
            : '<div class="mv-muted">Everything is here.</div>'}
            ${c.env?.state === 'building' ? '<div class="mv-muted">The environment is being built (some minutes; the notifications show how far it is).</div>' : ''}
            <div class="mv-dl"></div></div></div>
        <div class="mv-check"><span>${all ? '▶' : '⬜'}</span><div class="wide"><b>4. Try it</b> <span class="mv-muted">a 30-second test video that goes through every part in turn</span>
            <div class="mv-muted">The song (two takes), the stills, then five shots filmed and joined. About 15 to 30 minutes on a 16 GB card. Its page shows each part as it is made, so if one fails you see which. Delete it when you are done (🗑 at the top of its page).</div>
            <div class="mv-row"><button class="btn mv-test"${all ? '' : ' disabled'}>Make the test video</button>${all ? '' : '<span class="mv-muted">once steps 1 to 3 are done</span>'}</div></div></div>
        <div class="mv-check"><span>⏏</span><div class="wide"><b>Free the card</b> <span class="mv-muted">for an out-of-memory error: ends a song model left running (after a crash or a restart) and asks ComfyUI to let go of its models, then says how much of the card is free</span>
            <div class="mv-row"><button class="btn mv-free">Free the card</button></div></div></div>
    </div>
    <div class="mv-card"><div class="mv-cardhead"><b>The parts</b><span class="mv-muted">what each one is, where it goes, and its licence</span></div>
        <div class="mv-check">${tick(c.video.ok)}<div class="wide"><b>Video model</b> <span class="mv-muted">LTX-2.5</span> ${pick('video_workflow', c.makers.video, flows('video'))}
            <div class="mv-muted">${esc(c.video.words)}</div>${files('video')}<div class="mv-row">${c.token ? get('video', 'the video model') : ''}</div>
            <div class="mv-muted">${esc(c.licence.video)}</div></div></div>
        <div class="mv-check">${tick(c.stills.ok)}<div class="wide"><b>Picture model</b> <span class="mv-muted">Qwen-Image-2.1</span> ${pick('stills_workflow', c.makers.stills, flows('image'))}
            <div class="mv-muted">${esc(c.stills.words)}</div>${files('stills')}<div class="mv-row">${get('stills', 'the picture model')}</div>
            <div class="mv-muted">${esc(c.licence.stills)}</div></div></div>
        <div class="mv-check">${tick(c.song.ok)}<div class="wide"><b>Song model</b> <span class="mv-muted">YuE2-3B, in an environment of its own</span>
            <div class="mv-muted">${esc(c.song.words)} Not needed for a video made to a song you bring.</div>
            <div class="mv-row">${pickf('Precision', pick('song_precision', c.precision, [['full', 'Full (bf16), as YuE2 was made'], ['fp8', 'FP8 (RTX 40 or newer)']]))}<span class="mv-muted">pick by ear: each makes its own takes, so switching back finds the old ones again</span></div>
            <div class="mv-row">${envTodo ? `<button class="btn mv-env">${c.env.state === 'stale' ? 'Rebuild' : 'Build'} the environment (several GB, some minutes)</button>` : ''}
                ${!c.song.weights ? `<button class="btn" data-dl="song"${running ? ' disabled' : ''}>Download the song model (${c.song.gb} GB)</button>` : ''}</div>
            <div class="mv-muted">${esc(c.licence.song)}</div></div></div>
        <div class="mv-check">${tick(c.ears.ok)}<div class="wide"><b>Speech recogniser</b> <span class="mv-muted">times every shot to the words as they were sung</span>
            <div class="mv-muted">${esc(c.ears.words)}</div><div class="mv-row">${c.ears.ok ? '' : `<button class="btn" data-dl="ears"${running ? ' disabled' : ''}>Download it (${c.ears.gb} GB)</button>`}</div></div></div>
        <div class="mv-check">${tick(c.ffmpeg.ok)}<div class="wide"><b>ffmpeg</b><div class="mv-muted">${esc(c.ffmpeg.words || 'Found.')}</div></div></div>
    </div>
    <div class="mv-card"><div class="mv-cardhead"><b>How videos are made here</b></div>
        <div class="mv-check"><span>⚙</span><div class="wide"><b>Judge</b> <select data-set="judge"><option value="">nobody</option>${(st.judges || []).map(([k, n]) => `<option value="${esc(k)}"${c.judge === k ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>
            <div class="mv-muted">A vision model that looks at eight frames of every take after a video is made and leaves a note on the shot. It flags; it never has anything made again by itself. A judge that is not on this computer is sent those frames.</div></div></div>
        <div class="mv-check"><span>⚙</span><div class="wide"><b>Your rules for every video</b>
            <textarea class="mv-rules" rows="3" placeholder="Read by whoever directs a video here and by the judge.">${esc(c.rules)}</textarea><div class="mv-row"><button class="btn mv-rulessave">Save rules</button></div></div></div>
    </div>`;
    if (typed.rules != null && typed.rules !== st.drawnRules && $('.mv-rules')) $('.mv-rules').value = typed.rules;
    if (typed.token && $('.mv-token')) $('.mv-token').value = typed.token;
    st.drawnRules = c.rules;
    delete st.seen.dl; delete st.seen.dltext; drawDl();
}

const DLNAME = { video: 'the video model', stills: 'the picture model', song: 'the song model', ears: 'the speech recogniser', all: 'everything' };

function drawDl() {
    const c = st.setup, dl = c?.downloading, running = dl?.running;
    const nothing = c && !c.todo?.length && !['missing', 'stale', 'error'].includes(c.env?.state);
    if (!dl || !(running || dl.error) || (!running && (nothing || st.dlHidden === dl.error))) return put('.mv-dl', 'dl', '');      // an old error once nothing is missing, or dismissed
    if (!running) return put('.mv-dl', 'dl', `<div class="mv-row"><span class="mv-bad" style="flex:1">${esc(dl.error)}</span><button class="mv-ico mv-dlhide" title="Hide this">✕</button></div>`);
    // the Stop button is drawn once; only the text under it changes with every tick
    const shell = '<div class="mv-warn" style="display:flex;gap:8px;align-items:flex-start"><div class="mv-dltext" style="flex:1;display:flex;flex-direction:column;gap:6px"></div><button class="btn mv-dlstop">Stop</button></div>';
    if (st.seen.dl !== shell) delete st.seen.dltext;
    put('.mv-dl', 'dl', '<div class="mv-warn" style="display:flex;gap:8px;align-items:flex-start"><div class="mv-dltext" style="flex:1;display:flex;flex-direction:column;gap:6px"></div><button class="btn mv-dlstop">Stop</button></div>');
    const left = (dl.plan || []).length, size = dl.file && dl.total ? `: ${esc(dl.file)}, ${(dl.done / 2 ** 30).toFixed(1)} of ${(dl.total / 2 ** 30).toFixed(1)} GB` : dl.file ? `: ${esc(dl.file)}` : ' (the notifications show how far it is)';
    put('.mv-dltext', 'dltext', `<span>Downloading ${DLNAME[dl.what] || ''}${size}${left > 1 ? ` · ${left - 1} more after it` : ''}</span>
        ${dl.total ? `<div class="mv-bar"><i style="width:${Math.round(100 * dl.done / dl.total)}%"></i></div>` : ''}
        ${dl.env ? `<span class="mv-muted">${esc(dl.env)}</span>` : ''}${(dl.errors || []).map(x => `<span class="mv-bad">${esc(x)}</span>`).join('')}`);
}

async function loadSetup() {
    try { st.setup = await call('/setup'); } catch (e) { say(e); }
    if (!st.judges) fetch('/api/llm/providers').then(r => r.ok ? r.json() : {}).then(d => {
        st.judges = (d.providers || []).filter(p => p.enabled).map(p => [p.key, (p.display_name || p.key) + (p.supports_images ? ' \u{1F441}' : '')]); if (st.tab === 'setup') drawSetup();
    }).catch(() => {});
    drawList(); if (st.tab === 'setup') drawSetup();
}

const setting = body => fetchWithTimeout('/api/webui/plugins/musicvideo/settings', jsonOpts('PUT', body)).then(loadSetup, say);

// ---- talking to the server -------------------------------------------------------------------------------------

async function loadList() {
    try { const s = await call('/status'); st.list = s.videos; st.pictures = s.pictures; drawList(); } catch (e) { /* the next tick asks again */ }
}

async function load(fresh) {
    if (!st.name) return false;
    const round = ++st.round, edits = st.edits;
    let v; try { v = await call('/video/' + st.name); } catch (e) { if (fresh) say(e); return false; }
    if (round !== st.round || v.name !== st.name || !root) return false;
    if (fresh && st.edits !== edits && st.dirty) fresh = false;             // typed while it loaded: keep what was typed
    const changed = v.rev !== st.rev; st.v = v;
    if (fresh || (changed && !st.dirty)) {
        st.rev = v.rev; st.text = v.text; st.draft = null; st.m = v.data ? toModel(v.data) : null; st.dirty = false; st.behind = false;
        if (!st.m && st.tab === 'build') st.tab = 'code';
        if (!st.view) { st.view = v.video ? 'video' : st.m?.shots.length ? 'shots' : 'song'; if (v.form_loses && st.tab === 'build') st.tab = 'code'; }
        drawHead(); drawBody();
    } else { st.behind = changed && st.dirty; drawHead(); drawResults(); }
    return true;
}

function save() { return saving || (saving = doSave().finally(() => { saving = null; })); }      // one save at a time: a second click joins the first

async function doSave() {
    if (!st.v || !st.dirty) return true;
    const name = st.name, edits = st.edits;
    try {
        const body = st.tab === 'code' || !st.m ? { text: $('.mv-code')?.value ?? st.draft ?? st.text, rev: st.rev } : { data: toData(st.m), rev: st.rev };
        const r = await call('/video/' + name, jsonOpts('PUT', body));
        if (st.name !== name) return true;
        if (r?.rev) st.rev = r.rev;                                         // our own save is not someone else's edit
        if (st.edits === edits) { st.dirty = false; await load(true); } else drawHead();     // typed during the save: still unsaved
        loadList(); return true;
    } catch (e) { say(e); return false; }
}

async function open(name) {
    if (st.dirty && !(await save())) return;
    if (name !== st.name) { st.view = null; st.open = new Set(); st.flagged = false; }
    st.name = name || null; st.tab = name ? 'build' : 'setup'; st.v = null; st.m = null; st.rev = ''; st.dirty = false;
    drawList(); drawHead(); drawBody();
    if (name) await load(true); else loadSetup();
}

async function act(fn) {
    if (st.busy) return say('Still on the last thing you asked. Try again in a moment.', 'warning');
    st.busy = true;
    try { await fn(); } catch (e) { say(e); for (const k of Object.keys(st.seen)) if (k !== 'screen') delete st.seen[k]; } finally { st.busy = false; }      // refused: drawn again from what the server holds (the player is left playing)
    if (!root?.isConnected) return;
    await load(false); loadList();
}

function tick() {
    if (!root?.isConnected) return;
    loadList();
    if (st.tab === 'new') return;
    if (st.tab === 'setup') { if (++st.ticks % 5 === 0 && !st.setup?.downloading?.running && !root.querySelector('.mv-setup :focus')) return loadSetup(); if (st.setup?.downloading?.running) call('/setup/progress').then(p => { if (!p.running) return loadSetup(); st.setup.downloading = p; drawDl(); }).catch(() => {}); }
    else load(false);
}

async function goView(view) {
    if (view === 'code') { if (st.tab === 'code') return; if (st.dirty && !(await save())) return; st.tab = 'code'; }
    else {
        if (st.tab === 'code') { if (st.dirty && !(await save())) return; if (!st.m) return say('The text is not a file the form can show yet. Fix what it says above first.'); }
        if (st.tab === 'build' && st.view === view) return;
        st.tab = 'build'; st.view = view;
    }
    drawHead(); drawBody(); const sc = scroller(); if (sc) sc.scrollTop = 0;
}

// ---- what a person does ----------------------------------------------------------------------------------------

function onInput(e) {
    const el = e.target, k = el.dataset?.k;
    if (el.classList.contains('mv-code')) { st.draft = el.value; st.edits++; if (!st.dirty) { st.dirty = true; drawHead(); } return; }
    if (!k || !st.m) return;
    st.edits++;
    const ren = k.match(/^shots\.(\d+)\.name$/), was = ren && shotName(st.m.shots[+ren[1]], +ren[1]);
    const t = el.dataset.t;
    let val = el.value;
    if (t === 'bool') val = el.checked ? true : undefined;
    else if (t === 'notfalse') val = el.checked ? undefined : false;
    else if (t === 'tri') val = val === '' ? undefined : val === 'true';
    else if (t === 'num') val = val === '' ? undefined : Number(val);
    setPath(st.m, k, val);
    if (ren) {                                                      // a renamed shot keeps its row open and its place
        const now = shotName(st.m.shots[+ren[1]], +ren[1]), rowEl = root.querySelector(`.mv-shot[data-row="${CSS.escape(was)}"]`);
        if (st.open.delete(was)) st.open.add(now);
        if (rowEl) { rowEl.dataset.row = now; rowEl.querySelector('[data-toggle]')?.setAttribute('data-toggle', now); }
    }
    const m = k.match(/^shots\.(\d+)\.(at|frame|action)$/);
    if (m) { const s = $(`[data-sum="${m[1]}"]`); if (s) s.textContent = sum(st.m.shots[+m[1]]); }
    if (!st.dirty || k === 'title') { st.dirty = true; drawHead(); }
}

async function onChange(e) {
    const el = e.target;
    if (el.classList.contains('mv-songfile') && el.files[0]) {
        const fd = new FormData(); fd.append('file', el.files[0]);
        const name = st.name;
        showToast('Bringing the song in ...', 'success');
        try {
            await call(`/video/${name}/song`, { method: 'POST', body: fd }, 300000);
            if (st.name === name && st.m) { setPath(st.m, 'song.file', true); st.dirty = true; await save(); }
            else say(`The song is with "${name}". Tick "Use my own song" there.`, 'warning');
        } catch (err) { say(err); }
        return;
    }
    if (el.classList.contains('mv-picfile') && el.files[0]) {
        const fd = new FormData(); fd.append('file', el.files[0]); fd.append('name', $('.mv-picname').value || el.files[0].name.replace(/\.[^.]+$/, ''));
        try { await call('/pictures', { method: 'POST', body: fd }, 120000); await loadList(); if (st.tab === 'build' && st.view === 'look') drawBody(); } catch (err) { say(err); }
        return;
    }
    if (el.classList.contains('mv-importfile') && el.files[0]) {
        const fd = new FormData(); fd.append('file', el.files[0]); $('.mv-importsay').textContent = 'Bringing it in ...';
        try { const r = await call('/videos/import', { method: 'POST', body: fd }, 600000); await loadList(); showToast('Imported.', 'success'); if (st.tab === 'new') await open(r.name); }
        catch (err) { say(err); if ($('.mv-importsay')) $('.mv-importsay').textContent = ''; }
        return;
    }
    if (el.classList.contains('mv-onlyflag')) { st.flagged = el.checked; $('.mv-shots')?.classList.toggle('flagged', el.checked); return; }
    const vname = st.name;
    if (el.dataset.take) return act(() => call(`/video/${vname}/pick`, jsonOpts('POST', { what: 'song', value: el.dataset.take })));
    if (el.classList.contains('mv-watched')) return act(() => call(`/video/${vname}/watched`, jsonOpts('POST', { watched: el.checked })));
    if (el.dataset.set) return setting({ [el.dataset.set]: el.value });
    if (el.dataset.k && el.tagName === 'SELECT' && /\.(still|ref)$/.test(el.dataset.k)) onInput(e);
}

async function onClick(e) {
    const el = e.target.closest('[data-open],[data-view],[data-make],[data-add],[data-del],[data-move],[data-pick],[data-verdict],[data-redo],[data-dl],[data-picdel],[data-seek],[data-goto],[data-save],[data-openall],[data-toggle],button,a.mv-theirs,a.mv-songdrop');
    if (!el || !root.contains(el)) return;
    const d = el.dataset, name = st.name;                           // the video clicked on, whatever is open by the time an await returns
    if (el.matches('a.mv-theirs,a.mv-songdrop,[data-picdel]')) e.preventDefault();
    if (d.open !== undefined) return open(d.open);
    if (el.classList.contains('mv-new')) { if (st.dirty && !(await save())) return; st.tab = 'new'; st.name = null; st.v = null; st.m = null; drawList(); drawHead(); drawBody(); return; }
    if (el.classList.contains('mv-newempty')) return newVideo({ title: $('.mv-newtitle').value });
    if (el.classList.contains('mv-newwrite')) return newVideo({ idea: $('.mv-newidea').value, title: $('.mv-newtitle').value });
    if (el.classList.contains('mv-free')) { el.disabled = true; try { const r = await call('/free', jsonOpts('POST'), 60000); showToast(r.words, 'success'); } catch (err) { say(err); } finally { el.disabled = false; } return; }
    if (el.classList.contains('mv-test')) {
        if (st.writing) return; st.writing = true; el.disabled = true;
        try { const r = await call('/videos', jsonOpts('POST', { test: true }), 120000); await loadList(); showToast('Making the test video. Its page shows how far it is; this page can be closed.', 'success'); if (st.tab === 'setup' || st.tab === 'new') { await open(r.name); goView('video'); } }
        catch (err) { say(err); el.disabled = false; } finally { st.writing = false; }
        return;
    }
    if (d.view) return goView(d.view);
    if (d.save) { const [url, fname] = d.save.split('|'); return saveUrl(url, fname); }
    if (d.seek !== undefined) { const p = $('.mv-player'); if (p) { p.currentTime = +d.seek + 0.01; p.play().catch(() => {}); p.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } return; }
    if (d.goto) { st.open.add(d.goto); st.flagged = false; await goView('shots'); root.querySelector(`.mv-shot[data-row="${CSS.escape(d.goto)}"]`)?.scrollIntoView({ block: 'start', behavior: 'smooth' }); return; }
    if (d.openall) { for (const s of root.querySelectorAll('.mv-shot')) { s.classList.toggle('open', d.openall === '1'); s.querySelector('[data-toggle]')?.setAttribute('aria-expanded', d.openall === '1'); d.openall === '1' ? st.open.add(s.dataset.row) : st.open.delete(s.dataset.row); } return; }
    if (el.classList.contains('mv-save')) return save();
    if (el.classList.contains('mv-theirs')) { const was = st.dirty; st.dirty = false; if (!(await load(true))) { st.dirty = was; drawHead(); } return; }
    if (d.make) return act(async () => { if (await save() && st.name === name) { await call(`/video/${name}/make`, jsonOpts('POST', { upto: d.make })); showToast(d.make === 'stills' ? 'Drawing the stills.' : 'Making the video. It takes a while; this page can be closed.', 'success'); } });
    if (el.classList.contains('mv-stop')) return act(() => call(`/video/${name}/stop`, jsonOpts('POST')));
    if (el.classList.contains('mv-delete')) {
        if (!confirm(`Delete "${st.m?.title || st.name}" and everything made for it? This cannot be undone.`)) return;
        try { await call('/video/' + st.name, { method: 'DELETE' }); st.dirty = false; await loadList(); open(''); } catch (err) { say(err); }
        return;
    }
    if (d.add) {
        const free = () => { let n = st.m.shots.length + 1; while (st.m.shots.some(s => s.name === `shot_${n}`)) n++; return `shot_${n}`; };
        const fresh = d.add === 'shots' ? { name: free(), at: '', frame: '', action: '' } : d.add === 'cast' ? { name: '', who: '', look: '' } : { name: '', text: '' };
        st.m[d.add].push(fresh); st.edits++; if (d.add === 'shots') { st.open.add(fresh.name); st.flagged = false; }
        st.dirty = true; drawHead(); drawBody(); return;
    }
    if (d.del) { e.stopPropagation(); const [list, i] = d.del.split('.'); st.m[list].splice(+i, 1); st.edits++; st.dirty = true; drawHead(); drawBody(); return; }
    if (d.move) {
        const [i, by] = d.move.split(',').map(Number), j = i + by;
        if (j < 0 || j >= st.m.shots.length) return;
        [st.m.shots[i], st.m.shots[j]] = [st.m.shots[j], st.m.shots[i]]; st.edits++; st.dirty = true; drawHead(); drawBody(); return;
    }
    if (d.toggle) { const s = el.closest('.mv-shot'), on = !s.classList.contains('open'); s.classList.toggle('open', on); el.setAttribute('aria-expanded', on); on ? st.open.add(d.toggle) : st.open.delete(d.toggle); return; }
    if (d.pick) { const [what, n] = d.pick.split(','); return act(() => call(`/video/${name}/pick`, jsonOpts('POST', { what, value: +n }))); }
    if (d.verdict) {
        const [shot, ok] = d.verdict.split(','); let why = '';
        if (ok === '0') { why = prompt('What is wrong with it? (a few words, for whoever fixes it)') ?? null; if (why === null) return; }
        return act(() => call(`/video/${name}/verdict`, jsonOpts('POST', { shot, ok: ok === '1', why })));
    }
    if (d.redo) { const [kind, shot] = d.redo.split(','); return act(async () => { if (await save() && st.name === name) await call(`/video/${name}/make`, jsonOpts('POST', { upto: 'video', [kind]: [shot] })); }); }
    if (el.classList.contains('mv-songdrop')) { return act(async () => { await call(`/video/${name}/song`, { method: 'DELETE' }); if (st.name === name && st.m) { setPath(st.m, 'song.file', undefined); st.dirty = true; await save(); } }); }
    if (d.picdel) { if (confirm(`Remove the picture "${d.picdel}"?`)) { try { await call('/picture/' + encodeURIComponent(d.picdel), { method: 'DELETE' }); await loadList(); drawBody(); } catch (err) { say(err); } } return; }
    if (d.dl) { try { await call('/setup/download', jsonOpts('POST', { what: d.dl })); } catch (err) { say(err); } return loadSetup(); }
    if (el.classList.contains('mv-dlhide')) { st.dlHidden = st.setup?.downloading?.error; return drawDl(); }
    if (el.classList.contains('mv-dlstop')) { await call('/setup/stop', jsonOpts('POST')).catch(say); return loadSetup(); }
    if (el.classList.contains('mv-tokensave')) { const t = $('.mv-token').value.trim(); if (t) setting({ hf_token: t }); return; }
    if (el.classList.contains('mv-rulessave')) return setting({ house_rules: $('.mv-rules').value });
    if (el.classList.contains('mv-env')) {
        try { await fetchWithTimeout('/api/plugins/musicvideo/build-env', { method: 'POST' }); showToast('Building the environment. The notifications show how far it is.', 'success'); } catch (err) { say(err); }
        return loadSetup();
    }
}

async function newVideo(body) {
    if (!(body.idea ?? body.title ?? '').trim()) return say(body.idea !== undefined ? 'Say what the video is about.' : 'Give it a title.');
    if (st.writing) return;
    st.writing = true;
    if (body.idea) { $('.mv-newsay').textContent = 'Writing ...'; $('.mv-newwrite').disabled = true; }
    try {
        const r = await call('/videos', jsonOpts('POST', body), 400000);
        if (r.error) say('The file that was written still needs fixing. It is there for you to finish.', 'warning');
        else if (r.who) showToast(`Written by ${r.who}.`, 'success');
        await loadList();
        if (st.tab === 'new') await open(r.name);                       // only when you are still waiting here
    } catch (e) { say(e); if ($('.mv-newwrite')) { $('.mv-newwrite').disabled = false; $('.mv-newsay').textContent = ''; } }
    finally { st.writing = false; }
}

function onKey(e) {                                    // Enter or Space on a clickable that is not a real button
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('[role=button]:not(button)')) { e.preventDefault(); e.target.click(); }
}

const onLeave = e => { if (st.dirty) { e.preventDefault(); e.returnValue = ''; } };

export function render(container) {
    root = container; styles(); st.seen = {};
    container.innerHTML = `<div class="mv-wrap"><div class="mv"><div class="mv-side"><button class="btn mv-go mv-new">+ New video</button>
        <div class="mv-list" style="display:flex;flex-direction:column;gap:6px;"></div><div class="mv-setupitem" style="margin-top:6px"></div></div>
        <div class="mv-main"><div class="mv-head"></div><div class="mv-body" style="display:flex;flex-direction:column;gap:14px;"></div></div></div></div>`;
    container.addEventListener('input', onInput); container.addEventListener('change', onChange); container.addEventListener('click', onClick); container.addEventListener('keydown', onKey);
    window.addEventListener('beforeunload', onLeave);
    drawList(); drawHead(); drawBody();
    loadList().then(() => { if (st.tab === 'new') return; if (st.name && st.list.some(v => v.name === st.name)) load(!st.dirty); else if (st.list.length && st.tab !== 'setup') open(st.list[0].name); else { st.tab = 'setup'; drawList(); drawHead(); drawBody(); } });
    loadSetup();
    const timer = setInterval(() => { if (root === container) tick(); }, 2500);      // this mount's own poll: another mount's cleanup cannot stop it
    return () => {
        clearInterval(timer); st.round++;
        container.removeEventListener('input', onInput); container.removeEventListener('change', onChange); container.removeEventListener('click', onClick); container.removeEventListener('keydown', onKey);
        window.removeEventListener('beforeunload', onLeave);
        if (root === container) root = null;
    };
}
