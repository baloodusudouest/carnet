<script>
  // Icône au trait (24 × 24) dessinée par Svelte à partir des chemins de lib/icones.js : jamais de {@html}.
  // `d` est une chaîne écrite dans le code de l'appli (« <path d="…"/><circle …/> ») : on en lit les formes et leurs
  // attributs, et Svelte les crée comme des éléments SVG (rien n'est jamais interprété comme du HTML).
  let { d = '', taille = 24, trait = 1.8, class: classe = '' } = $props()
  const formes = $derived(
    [...String(d).matchAll(/<(path|circle|rect|line|polyline|polygon|ellipse)\b([^>]*?)\/?>/g)].map((m) => ({
      nom: m[1],
      attrs: Object.fromEntries([...m[2].matchAll(/([\w-]+)="([^"]*)"/g)].map((a) => [a[1], a[2]])),
    })),
  )
</script>

<svg viewBox="0 0 24 24" width={taille} height={taille} fill="none" stroke="currentColor" stroke-width={trait}
     stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" class={classe}>
  {#each formes as f, i (i)}<svelte:element this={f.nom} {...f.attrs} />{/each}
</svg>
