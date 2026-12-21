<script>
  // Les réglages propres à un lien (`reglages: [{ cle, nom }]` sur la fiche du service, socle 0.17.1), montrés SOUS la fiche
  // avec leur « Enregistrer » : un réglage n'est qu'à un endroit (Réglages ne le montre plus). Un réglage oui/non est un
  // interrupteur, un texte est un champ. Valeurs et aides : GET /api/reglages ; écriture : PUT /api/reglages (seules les
  // clés changées partent ; le serveur contrôle, écrit au Journal et vaut aussitôt).
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { phrase } from '$lib/format.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import Interrupteur from '$lib/components/Interrupteur.svelte'

  let { reglages, titre = 'Réglages de ce lien' } = $props()
  let valeurs = $state(null)       // ce que le serveur a
  let brouillon = $state({})
  let champs = $state({})
  let message = $state('')
  let erreurs = $state({})
  let envoi = $state(false)
  const cles = $derived(reglages.map((r) => r.cle))
  const modifie = $derived(!!valeurs && cles.some((c) => brouillon[c] !== valeurs[c]))

  async function lire() {
    try {
      const r = await api.get('/api/reglages')
      champs = r.champs ?? {}
      valeurs = Object.fromEntries(cles.map((c) => [c, r.reglages?.[c] ?? (typeof r.reglages?.[c] === 'boolean' ? false : '')]))
      brouillon = { ...valeurs }
    } catch { /* déconnecté */ }
  }
  async function enregistrer(e) {
    e.preventDefault()
    envoi = true; message = ''; erreurs = {}
    try {
      const corps = Object.fromEntries(cles.filter((c) => brouillon[c] !== valeurs[c]).map((c) => [c, brouillon[c]]))
      await api.put('/api/reglages', corps)
      await lire()
      message = 'Réglage enregistré.'
    } catch (err) {
      if (err.champ) erreurs = { [err.champ]: err.message }
      else message = err.message
    }
    envoi = false
  }
  onMount(lire)
</script>

{#if valeurs}
  <form class="mt-4 flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" aria-label={titre} onsubmit={enregistrer} data-extras="reglages-lien">
    <h2 class="text-intertitre font-semibold">{titre}</h2>
    {#each reglages as r (r.cle)}
      {#if typeof valeurs[r.cle] === 'boolean'}
        <div class="flex items-center justify-between gap-3 text-secondaire">
          <span id={'lien-' + r.cle}>{r.nom}</span>
          <Interrupteur bind:coche={brouillon[r.cle]} libelleId={'lien-' + r.cle} />
        </div>
      {:else}
        <Champ label={r.nom} aide={phrase(champs[r.cle]?.aide ?? '')} erreur={erreurs[r.cle] ?? ''}>
          <input class="h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring" maxlength={champs[r.cle]?.maxi} bind:value={brouillon[r.cle]} />
        </Champ>
      {/if}
    {/each}
    <div class="flex flex-wrap items-center gap-3">
      <Button type="submit" attente={!modifie} disabled={envoi}>{envoi ? 'Enregistrement…' : 'Enregistrer'}</Button>
      {#if message}<span class="text-secondaire" role="status">{message}</span>{/if}
    </div>
  </form>
{/if}
