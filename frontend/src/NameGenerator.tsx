import { useState, type FormEvent } from 'react';

type Suggestion = { name: string; available: boolean };

export default function NameGenerator() {
  const [keywords, setKeywords] = useState('');
  const [style, setStyle] = useState('modern');
  const [length, setLength] = useState(24);
  const [includeHyphens, setIncludeHyphens] = useState(true);
  const [availableOnly, setAvailableOnly] = useState(false);
  const [rows, setRows] = useState<Suggestion[]>([]);
  const [favorites, setFavorites] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  async function generate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setRows([]);
    setMessage('');
    const c = new AbortController();
    const timer = setTimeout(() => c.abort(), 12000);
    try {
      const r = await fetch('/api/v1/tools/names', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          keywords,
          style,
          max_length: length,
          include_hyphens: includeHyphens,
          available_only: availableOnly,
          limit: 16,
        }),
        signal: c.signal,
      });
      if (!r.ok) throw Error('Unable to generate suggestions. Try again.');
      const result = await r.json();
      setRows(result.suggestions);
      if (!result.suggestions.length) {
        setMessage('Try shorter English keywords, a larger length limit, or unchecking Available only.');
      }
    } catch (e) {
      setMessage(e instanceof Error ? e.message : 'Request failed.');
    } finally {
      clearTimeout(timer);
      setBusy(false);
    }
  }

  return (
    <section className="features" id="name-generator">
      <div className="sectiontag">DEVELOPER TOOLS</div>
      <h2>Find your next name.</h2>
      <p className="muted">Free rule-based suggestions with internal registry checks. Public registration is not supported.</p>
      <form className="accountpanel" onSubmit={generate}>
        <label htmlFor="naming-keywords">Project keywords</label>
        <input
          id="naming-keywords"
          required
          maxLength={160}
          value={keywords}
          onChange={(e) => setKeywords(e.target.value)}
          placeholder="portfolio design studio"
        />
        <label htmlFor="naming-style">Naming style</label><div className="choice-grid" aria-label="Naming style shortcuts">{['modern','professional','minimal','startup','developer','creative'].map(s=><button type="button" key={s} aria-pressed={style===s} onClick={()=>setStyle(s)}>{s}</button>)}</div>
        <select id="naming-style" value={style} onChange={(e) => setStyle(e.target.value)}>
          {['modern', 'professional', 'minimal', 'startup', 'developer', 'creative'].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
        <label htmlFor="naming-length">Maximum length</label>
        <input
          id="naming-length"
          type="number"
          min={4}
          max={63}
          required
          value={length}
          onChange={(e) => setLength(Number(e.target.value))}
        />
        <div className="registrytools">
          <label className="checklabel">
            <input type="checkbox" checked={includeHyphens} onChange={(e) => setIncludeHyphens(e.target.checked)} />
            Include hyphenated names
          </label>
          <label className="checklabel">
            <input type="checkbox" checked={availableOnly} onChange={(e) => setAvailableOnly(e.target.checked)} />
            Available only
          </label>
        </div>
        <button disabled={busy}>{busy ? 'Generating…' : 'Generate names'}</button>
      </form>
      <p role="status">{message}</p>
      {rows.length > 0 && (
        <div className="tablewrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Registry status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.name}>
                  <td>{r.name}</td>
                  <td>{r.available ? 'Available internally' : 'Taken'}</td>
                  <td>
                    <div className="domainactions">
                      <button
                        type="button"
                        onClick={() =>
                          setFavorites((old) =>
                            old.includes(r.name) ? old.filter((n) => n !== r.name) : [...old, r.name],
                          )
                        }
                        aria-pressed={favorites.includes(r.name)}
                      >
                        {favorites.includes(r.name) ? 'Saved' : 'Favourite'}
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(r.name);
                            setMessage('Name copied.');
                          } catch {
                            setMessage('Clipboard unavailable. Copy the name manually.');
                          }
                        }}
                      >
                        Copy
                      </button>
                      {r.available && (
                        <a className="navcta" href={'/login?' + new URLSearchParams({ name: r.name })}>
                          Reserve
                        </a>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {favorites.length > 0 && <p>Session favourites: {favorites.join(', ')}</p>}
    </section>
  );
}
