<script>
  // Ce que carnet ajoute SOUS la fiche commune d'un service ouvert (Connexion, 3.26.0) : comparer (relire et comparer, sans
  // rien écrire), les différences qui attendent dans « À traiter », l'état de Millésime, et deux gestes rares et prudents
  // (« Relire quand même », « Forcer la copie »). Le geste principal (Synchroniser, Copier maintenant, Envoyer au kit) est
  // celui de la fiche. Aucune liste qui défile : les longs rapports se replient.
  import Search from '@lucide/svelte/icons/search'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Repliable from '$lib/components/Repliable.svelte'
  import BoutonSuivi from '$lib/components/BoutonSuivi.svelte'
  import { de, appel, tache, occupe } from '$lib/suivi.svelte.js'
  import { etat as global, rafraichirAccueil, rafraichirContacts } from '$lib/etat.svelte.js'

  let { cle, service, lectureSeule = false, onchange = () => {} } = $props()
  let rapport = $state(null)
  let message = $state('')
  const bloque = $derived(lectureSeule || occupe() || global.accueil?.tache?.etat === 'en_cours')

  async function comparer() {
    message = ''; rapport = null
    try {
      rapport = await appel('comparer-' + cle, () => api.post(`/api/connexion/${cle}/verifier`))
      await Promise.all([onchange(), rafraichirAccueil()])
    } catch (err) { message = err.message }
  }
  async function forcerCopie() {
    message = ''
    try {
      await tache('forcer-copie', '/api/synology', { forcer: true }, 'synology')
      rapport = null
      await Promise.all([onchange(), rafraichirContacts(), rafraichirAccueil()])
    } catch (err) { message = err.message }
  }
  async function relireQuandMeme() {
    message = ''
    try { await tache('relire', '/api/icloud/relire', { forcer: true }, 'relecture'); await onchange() } catch (err) { message = err.message }
  }
</script>

<div class="mt-4 flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" data-extras="service">
  <h2 class="text-intertitre font-semibold">Travail de carnet : {service.nom}</h2>

  {#if service.verifiable}
    <div class="flex flex-wrap items-center gap-3">
      <BoutonSuivi cle={'comparer-' + cle} libelle="Comparer" icone={Search} disabled={bloque || service.voyant === 'off'} onclick={comparer} />
      {#if service.differences}<Button variant="outline" href="#/a-traiter">{service.differences} différence{service.differences > 1 ? 's' : ''} dans À traiter</Button>{/if}
    </div>
    <p class="text-secondaire text-muted-foreground">Comparer relit {service.nom} et compare fiche par fiche, sans rien écrire : c'est plus long que « Vérifier », qui regarde seulement si le service répond.</p>
  {:else if service.differences}
    <div><Button variant="outline" href="#/a-traiter">{service.differences} différence{service.differences > 1 ? 's' : ''} dans À traiter</Button></div>
  {/if}

  {#if rapport && !rapport.ok}
    <p class="text-secondaire" role="alert">{service.nom} n'a pas répondu : {rapport.raison}</p>
  {:else if rapport}
    <div class="flex flex-col gap-3 border-t pt-3" role="status">
      {#if rapport.lignes.some((l) => l.sur)}
        <table class="w-full max-w-xl table-fixed border-collapse text-secondaire">
          <thead><tr class="text-left text-muted-foreground"><th scope="col" class="w-1/3 py-1"></th><th scope="col">Vues</th><th scope="col">Égales</th><th scope="col">Vides</th><th scope="col">Écarts</th></tr></thead>
          <tbody>
            {#each rapport.lignes as l}
              <tr class="border-t"><th scope="row" class="py-1 text-left font-medium break-words">{l.libelle}</th><td>{l.sur}</td><td>{l.identiques}</td><td>{l.vides}</td><td class={l.ecarts ? 'font-semibold text-foreground' : ''}>{l.ecarts}</td></tr>
            {/each}
          </tbody>
        </table>
      {/if}
      {#if rapport.couples?.length}
        <Repliable titre="Mariages, couple par couple" nombre={rapport.couples.length}>
          <table class="w-full table-fixed border-collapse text-secondaire">
            <thead><tr class="text-left text-muted-foreground"><th scope="col" class="py-1">Couple</th><th scope="col">carnet</th><th scope="col">Racines</th><th scope="col"></th></tr></thead>
            <tbody>
              {#each rapport.couples as x}
                <tr class="border-t"><th scope="row" class="py-1 text-left font-medium break-words"><a class="underline underline-offset-3" href={'#/contacts/' + encodeURIComponent(x.uid)}>{x.couple}</a></th>
                  <td class="break-words">{x.carnet || '—'}</td><td class="break-words">{x.arbre || '—'}</td><td class="break-words text-muted-foreground">{x.etat}</td></tr>
              {/each}
            </tbody>
          </table>
        </Repliable>
      {/if}
      {#each rapport.notes as n}<p class="text-secondaire text-muted-foreground">{n}</p>{/each}
      {#if rapport.lignes.some((l) => l.sur) && !rapport.ecarts.length}
        <p class="text-secondaire text-valide">Aucun écart.</p>
      {:else if rapport.ecarts.length}
        <Repliable titre="Écarts" nombre={rapport.ecarts.length}>
          <ul class="flex flex-col text-secondaire">
            {#each rapport.ecarts as x}
              <li class="border-t py-2"><span class="text-muted-foreground">{x.libelle} · {x.etat_libelle}</span><br />
                <a class="underline underline-offset-3" href={'#/contacts/' + encodeURIComponent(x.uid)}>{x.nom}</a> — carnet : {x.carnet || 'rien'} ; {service.nom} : {x.autre || 'rien'}<br />
                <span class="text-muted-foreground">{x.suite}</span></li>
            {/each}
          </ul>
        </Repliable>
      {/if}
    </div>
  {/if}

  {#if cle === 'millesime' && service.millesime}
    {@const m = service.millesime}
    {#if !m.configure}
      <p class="text-secondaire text-muted-foreground">Millésime n'est pas encore relié à carnet : la fiche ci-dessus dit ce qu'il manque.</p>
    {:else if m.ok}
      {#if m.message}<p class="text-secondaire" role="status">{m.message}</p>{/if}
      <table class="w-full max-w-xl table-fixed border-collapse text-secondaire">
        <tbody>
          <tr class="border-t"><th scope="row" class="w-2/3 py-1 text-left font-medium">Photos à dater</th><td>{m.a_dater}</td></tr>
          <tr class="border-t"><th scope="row" class="py-1 text-left font-medium">À trancher</th><td>{m.a_trancher}</td></tr>
          <tr class="border-t"><th scope="row" class="py-1 text-left font-medium">Groupes de visages à nommer</th><td>{m.a_nommer}</td></tr>
          <tr class="border-t"><th scope="row" class="py-1 text-left font-medium">Visages à analyser sur le PC</th><td>{m.a_analyser}</td></tr>
          <tr class="border-t"><th scope="row" class="py-1 text-left font-medium">Photos datées</th><td>{m.validees}</td></tr>
        </tbody>
      </table>
      {#if m.sans_anniversaire}<div><Button variant="outline" href="#/completer">{m.sans_anniversaire} personne{m.sans_anniversaire > 1 ? 's' : ''} sans anniversaire</Button></div>{/if}
    {/if}
  {/if}

  {#if cle === 'synology' && service.voyant === 'erreur'}
    <div class="flex flex-col items-start gap-2 border-t pt-3">
      <BoutonSuivi cle="forcer-copie" libelle="Forcer la copie" icone={RefreshCw} disabled={bloque} onclick={forcerCopie} />
      <p class="text-secondaire text-muted-foreground">À utiliser après une erreur : la copie est refaite en entier, sans attendre la prochaine différence.</p>
    </div>
  {/if}
  {#if cle === 'icloud'}
    <div class="flex flex-col items-start gap-2 border-t pt-3">
      <BoutonSuivi cle="relire" libelle="Relire quand même" icone={RefreshCw} disabled={bloque} onclick={relireQuandMeme} />
      <p class="text-secondaire text-muted-foreground">Sert après un arrêt de sécurité : quand plus de 5 % des fiches semblent avoir disparu d'un coup et que tu as vérifié sur l'iPhone que c'est voulu.</p>
    </div>
  {/if}
  {#if message}<p class="text-secondaire" role="alert">{message}</p>{/if}
</div>
