/** Indices of branches whose removal keeps the island connected (not bridges). */
export function nonBridges(n: number, br: { from: number; to: number }[]) {
  const ok: number[] = [];
  for (let k = 0; k < br.length; k++) {
    const adj: number[][] = Array.from({ length: n }, () => []);
    br.forEach((b, j) => { if (j !== k) { adj[b.from].push(b.to); adj[b.to].push(b.from); } });
    const seen = new Uint8Array(n); const st = [0]; seen[0] = 1; let c = 1;
    while (st.length) { const u = st.pop()!; for (const v of adj[u]) if (!seen[v]) { seen[v] = 1; c++; st.push(v); } }
    if (c === n) ok.push(k);
  }
  return ok;
}
