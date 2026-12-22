<script>
  import { dateCourte } from '$lib/dates.ts'
  import { Button } from '$lib/components/ui/button/index.js'
  import Repliable from '$lib/components/Repliable.svelte'
  // 2.29 : « Pour les journaux » — ce que le propriétaire sait d'une personne (passions, manies, petites histoires),
  // lu et complété par Gazette pour les rumeurs loufoques de La Récidive. Reste dans carnet : jamais dans iCloud.
  // 2.33 : le texte libre devient la « Fiche complète » (pépites par rubriques, composant FicheJournaux).
  import { api } from '../lib/api.js'
  import { dire, erreur } from '../lib/etat.svelte.js'
  import FicheJournaux from './FicheJournaux.svelte'

  let { uid, journaux, onchange = () => {} } = $props()
  const j = $derived(journaux)

  const NOMS = { recidive: 'La Récidive', gazette: 'La Gazette' }
  const dateLisible = dateCourte
  async function rattacher(m) {
    try {
      await api.put(`/api/livre-or/${m.id}/rattacher`, { uid })
      dire('Mot du livre d\'or rattaché à cette fiche.')
      onchange()
    } catch (err) { erreur(err) }
  }
</script>

<div class="feuille bloc journaux">
  <h2 class="titre">Pour les journaux</h2>
  <!-- 2.33 : la fiche complète remplace le texte libre (versé une fois en pépites « À trier ») -->
  <p class="discret petit">Pour La Récidive et la Gazette : plus elle est fournie, plus l'IA du PC écrit juste.
    Rangé dans carnet seulement, modifiable aussi depuis Gazette ; rien n'est écrit dans iCloud.</p>
  <FicheJournaux {uid} />

  <!-- 2.31 : livre d'or de la maison (envoyé par Home Assistant) -->
  <h3 class="sous-titre">Livre d'or</h3>
  {#if j.livre_or?.length}
    <Repliable titre="Mots du livre d'or" nombre={j.livre_or.length}>
    <ul class="livre">
      {#each j.livre_or as m (m.id)}
        <li><p class="mot">« {m.message} »</p><p class="discret petit">{dateLisible(m.le)}{m.chambre ? ` · ${m.chambre}` : ''}{m.nom ? ` · signé ${m.nom}` : ''}</p></li>
      {/each}
    </ul>
    </Repliable>
  {:else}<p class="discret petit">Aucun mot : ceux qu'elle ou il laissera dans le livre d'or de la chambre arriveront ici.</p>{/if}
  {#if j.orphelins?.length}
    <details class="orphelins">
      <summary class="petit">Mots non rattachés ({j.orphelins.length}) : signataire que carnet n'a pas reconnu</summary>
      <ul class="livre">
        {#each j.orphelins as m (m.id)}
          <li><p class="mot">« {m.message} »</p>
            <p class="discret petit">{dateLisible(m.le)} · signé « {m.nom} »{m.chambre ? ` · ${m.chambre}` : ''}
              <Button variant="outline" size="sm" onclick={() => rattacher(m)}>C'est cette personne</Button></p></li>
        {/each}
      </ul>
    </details>
  {/if}

  <!-- 2.30 : numéros approuvés dans Gazette (lecture seule ici) -->
  <h3 class="sous-titre">Journaux parus</h3>
  {#if j.parus?.length}
    <Repliable titre="Journaux parus" nombre={j.parus.length}>
    <ul class="parus">
      {#each j.parus as p (p.cle)}
        <li>
          <details>
            <summary><b>{dateLisible(p.le)} — {NOMS[p.journal] ?? p.journal}{p.numero ? ` N° ${p.numero}` : ''}</b>{p.titre ? ` · ${p.titre}` : ''}</summary>
            {#if p.evenement}<p class="petit"><span class="discret">Événement :</span> {p.evenement}</p>{/if}
            {#if p.indices}<p class="petit"><span class="discret">Indices :</span> {p.indices}</p>{/if}
            {#if p.descriptions?.length}<p class="petit discret">Photos (pour l'IA)</p><ul class="petit">{#each p.descriptions as x}<li>{x}</li>{/each}</ul>{/if}
            {#if p.textes?.length}<p class="petit discret">Imprimé</p><ul class="petit">{#each p.textes as x}<li>{x}</li>{/each}</ul>{/if}
          </details>
        </li>
      {/each}
    </ul>
    </Repliable>
  {:else}<p class="discret petit">Aucun numéro encore : Gazette en ajoute un à chaque Récidive approuvée.</p>{/if}
</div>

<style>
  .sous-titre { font-size: var(--text-courant); margin: 1.25rem 0 0.5rem; }
  .livre { display: grid; gap: 0.5rem; padding: 0; list-style: none; }
  .livre .mot { font-style: italic; white-space: pre-line; margin: 0; overflow-wrap: anywhere; }
  .livre p { margin: 0.25rem 0; }
  .orphelins summary { cursor: pointer; margin-top: 0.5rem; }
  .parus { display: grid; gap: 0.5rem; padding: 0; list-style: none; }
  .parus summary { cursor: pointer; overflow-wrap: anywhere; }
  .parus ul { margin: 0.25rem 0 0.5rem 1rem; padding: 0; }
  .parus p { margin: 0.25rem 0; overflow-wrap: anywhere; }
</style>
