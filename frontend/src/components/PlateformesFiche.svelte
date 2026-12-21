<script>
  // Plateformes d'une fiche (3.26.0) : chaque plateforme est une icône ; la toucher ouvre un petit menu.
  //   reliée  : « Ouvrir dans… » (quand on a l'adresse) et « Délier » (appui maintenu : c'est un retrait) ;
  //   grisée  : « Relier » (remplace l'ancienne liste « Ajouter un profil… »).
  // Sillage n'est jamais reliée : son icône ouvre le chemin de vie, et porte le réglage « jamais montrée aux invités ».
  import { PLATEFORMES, ORDRE_FICHE, RESEAUX } from '../lib/plateformes.js'
  import { absents, logoReseau } from '../lib/logos.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import Interrupteur from '$lib/components/Interrupteur.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'

  let { donnees, liees = [], attente = false, aide = {},
        ondelier, ondelierReseau, onlinkedinDelier, onrelier, onchercher, onlier, onmasque, proches = null } = $props()

  let ouvert = $state('')            // plateforme dont le menu est ouvert
  let profil = $state('')
  const f = $derived(donnees.fiche)
  const sillage = $derived(!!donnees.sillage)
  const reliee = (p) => p === 'sillage' ? sillage : liees.includes(p)
  const visibles = $derived(ORDRE_FICHE.filter((p) => p !== 'icloud' && (p !== 'sillage' || sillage)))
  const sites = (p) => (f?.sites || []).filter((x) => x.type === p).map((x) => x.valeur)
  const lien = (p) => {
    if (p === 'arbre') return donnees.arbre?.racines || ''
    if (p === 'sillage') return donnees.sillage || ''
    if (p === 'linkedin') return donnees.linkedin?.url || ''
    return sites(p).find((v) => /^https?:\/\//i.test(v)) || ''
  }
  const detail = (p) => p === 'linkedin'
    ? ([donnees.linkedin?.fonction, donnees.linkedin?.societe].filter(Boolean).join(', '))
    : sites(p).join(', ')
  const NOM_LIEN = { arbre: 'Racines', sillage: 'Sillage' }
  function basculer(p) { ouvert = ouvert === p ? '' : p; profil = p === 'whatsapp' ? (f.telephones[0]?.valeur || '') : ''; if (ouvert === 'immich' && !reliee('immich')) onchercher?.() }
  function touche(e) { if (e.key === 'Escape') ouvert = '' }
  const proposes = $derived((proches || []).filter((x) => x.service === ouvert && !donnees.liaisons?.[x.service]))
</script>

<svelte:window onkeydown={touche} />

<div class="flex min-w-0 flex-col gap-3" role="group" aria-label="Plateformes">
  <div class="flex flex-wrap gap-2">
    {#each visibles as p (p)}
      {@const r = reliee(p)}
      <Button variant="outline" size="icon" class={['plateforme-bouton', !r && 'opacity-60']} aria-haspopup="menu" aria-expanded={ouvert === p}
              aria-label={PLATEFORMES[p].nom + (r ? '' : ' (pas lié)')} data-plateforme={p} onclick={() => basculer(p)}>
        {#if absents[p]}<span class="text-petit font-bold">{PLATEFORMES[p].court}</span>
        {:else}<img class="size-6 rounded object-contain" src={logoReseau(p)} alt="" loading="lazy" decoding="async" onerror={() => (absents[p] = true)} />{/if}
      </Button>
    {/each}
  </div>

  {#if ouvert}
    {@const p = ouvert}
    <div class="flex min-w-0 flex-col gap-2 rounded-xl border bg-background p-3" role="menu" aria-label={PLATEFORMES[p].nom}>
      <p class="text-secondaire font-medium">{PLATEFORMES[p].nom}{reliee(p) && detail(p) ? ' : ' + detail(p) : ''}</p>
      {#if reliee(p)}
        {#if lien(p)}
          <Button variant="outline" role="menuitem" href={lien(p)} target="_blank" rel="noopener">Ouvrir dans {NOM_LIEN[p] || PLATEFORMES[p].nom}</Button>
        {/if}
        {#if p === 'sillage' && donnees.arbre}
          <div class="flex items-center justify-between gap-3 text-secondaire">
            <span id="masque-sillage">Jamais montrée aux invités dans l'arbre de Sillage</span>
            <Interrupteur coche={donnees.arbre.masque} libelleId="masque-sillage" onchange={(v) => onmasque(v)} />
          </div>
        {/if}
        {#if p === 'immich' || p === 'arbre'}
          <BoutonMaintenu nom="Délier" forme="bouton" role="menuitem" disabled={attente} onconfirme={() => { const cible = p; ouvert = ''; ondelier(cible) }} />
        {:else if p === 'linkedin'}
          <BoutonMaintenu nom="Délier" forme="bouton" role="menuitem" disabled={attente} onconfirme={() => { ouvert = ''; onlinkedinDelier() }} />
        {:else if RESEAUX.includes(p)}
          <BoutonMaintenu nom="Délier" forme="bouton" role="menuitem" disabled={attente} onconfirme={() => { const cible = p; ouvert = ''; ondelierReseau(cible) }} />
          <p class="text-secondaire text-muted-foreground">{detail(p) ? `${detail(p)} sera retiré de la carte iCloud` : 'La liaison sera retirée'}, et cette personne ne sera plus proposée pour cette fiche.</p>
        {/if}
      {:else if p === 'immich' || p === 'arbre'}
        {#if proches === null}<p class="text-secondaire text-muted-foreground" role="status">Recherche…</p>
        {:else if !proposes.length}<p class="text-secondaire text-muted-foreground">Aucune personne au nom proche.</p>
        {:else}
          {#each proposes as x}
            <Button variant="outline" role="menuitem" onclick={() => onlier(x.service, x.id)}>Relier : {x.nom} ({x.score} %)</Button>
          {/each}
        {/if}
      {:else if p === 'linkedin'}
        <Button variant="outline" role="menuitem" href="#/connexion">Relier dans Connexion</Button>
      {:else if RESEAUX.includes(p)}
        {#if p === 'whatsapp'}
          {#if f.telephones.length}
            <Champ label="Numéro WhatsApp">
              <select class="h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant" bind:value={profil}>
                {#each f.telephones as t}<option value={t.valeur}>{t.affichage || t.valeur}</option>{/each}
              </select>
            </Champ>
          {:else}<p class="text-secondaire text-muted-foreground">Ajoute d'abord un numéro à la fiche.</p>{/if}
        {:else}
          <Champ label={'Profil ' + PLATEFORMES[p].nom}>
            <input class="h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring" type="text" bind:value={profil}
                   placeholder={aide[p]} autocapitalize="off" autocomplete="off" spellcheck="false" />
          </Champ>
        {/if}
        <Button role="menuitem" disabled={attente || !profil.trim()} onclick={() => { const v = profil, cible = p; ouvert = ''; onrelier(cible, v) }}>Relier</Button>
        <p class="text-secondaire text-muted-foreground">Le profil est écrit dans la fiche iCloud (champ site), visible sur l'iPhone.</p>
      {/if}
    </div>
  {/if}
</div>
