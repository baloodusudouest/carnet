<script>
  // « Connexion » (3.26.0) : l'écran commun des services (une fiche par service, ancien « Outils » compris) et, SOUS la fiche du
  // service ouvert, ce qui est propre à carnet : comparer, Millésime, gestes rares, réseaux (dépôt de fichier, connexion,
  // personnes sans fiche) et les réglages propres au lien (`reglages_lien`, avec leur « Enregistrer »).
  // Services ne sait pas dessiner ces blocs : ils vivent juste en dessous et suivent la tuile ouverte (aria-expanded) ;
  // avec peu de services (pas de tuiles), tout est montré.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import Services from '$lib/services/Services.svelte'
  import ExtrasService from '$lib/connexion/ExtrasService.svelte'
  import ExtrasReseau from '$lib/connexion/ExtrasReseau.svelte'
  import ReglagesLien from '$lib/connexion/ReglagesLien.svelte'

  let { lectureSeule = false, ongeste = null, ondeconnecte = null, cles = {} } = $props()
  let racine = $state(null)
  let ouvert = $state('')            // id du service dont la fiche est ouverte ; « * » : pas de tuiles
  let services = $state([])          // fiches communes (GET /api/maison/services)
  let travail = $state(null)         // GET /api/connexion : le travail de carnet par service (clé → état)
  let version = $state(0)
  const RESEAUX = ['linkedin', 'telegram', 'facebook', 'instagram']

  export async function relire() {
    await Promise.all([lireServices(), lireTravail()])
    version++
  }
  async function lireTravail() { try { travail = await api.get('/api/connexion') } catch { travail = null } }
  const choisis = $derived(ouvert === '*' ? services : services.filter((s) => s.id === ouvert))
  const liens = $derived(choisis.filter((s) => s.reglages?.length))
  const detail = (id) => travail?.services?.find((t) => t.cle === (cles[id] ?? id))

  function suivre() {
    if (!racine) return
    const tuiles = racine.querySelectorAll('[id^="tuile-"]')
    if (!tuiles.length) { ouvert = services.length && services.length <= 3 ? '*' : ''; return }
    const t = racine.querySelector('[id^="tuile-"][aria-expanded="true"]')
    ouvert = t ? t.id.slice('tuile-'.length) : ''
  }
  async function lireServices() {
    try {
      const r = await fetch('/api/maison/services', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      if (r.status === 401) { ondeconnecte?.(); return }
      services = (await r.json()).services ?? []
      suivre()
    } catch { services = [] }
  }
  onMount(() => {
    lireServices(); lireTravail()
    const observateur = new MutationObserver(suivre)
    observateur.observe(racine, { subtree: true, childList: true, attributes: true, attributeFilter: ['aria-expanded'] })
    suivre()
    return () => observateur.disconnect()
  })
</script>

<div bind:this={racine}>
  <Services {lectureSeule} {ondeconnecte} {ongeste} />
  <div id="extras-connexion" class="min-w-0" aria-label="Ce qui est propre à ce service">
    {#each choisis as s (s.id)}
      {#if RESEAUX.includes(s.id)}
        {#key version}<ExtrasReseau reseau={s.id} {lectureSeule} onchange={relire} />{/key}
      {:else if detail(s.id) && (detail(s.id).verifiable || detail(s.id).differences || ['millesime', 'icloud', 'synology'].includes(cles[s.id] ?? s.id))}
        <ExtrasService cle={cles[s.id] ?? s.id} service={detail(s.id)} {lectureSeule} onchange={relire} />
      {/if}
    {/each}
    {#each liens as s (s.id)}<ReglagesLien reglages={s.reglages} titre="Réglages : {s.nom}" />{/each}
  </div>
</div>
