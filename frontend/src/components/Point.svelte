<script>
  // Un point de la boîte « À traiter » : ce qui s'est passé, puis les décisions possibles
  import { api } from '../lib/api.js'
  import { aller, apresEcriture, erreur, dire } from '../lib/etat.svelte.js'
  import Avatar from './Avatar.svelte'
  import Changements from './Changements.svelte'
  let { point, ontraite } = $props()
  let attente = $state(false)
  const FAMILLE = ['mariage', 'mariage_different', 'deces_different']
  // Dates de famille : valeurs = [{ source, date }] ; date de naissance : valeurs = { service: date }
  let date = $state(FAMILLE.includes(point.motif) ? (point.donnees.valeurs?.[0]?.date || '')
    : Object.values(point.donnees.valeurs || {}).find((v) => v) || '')
  let saisie = $state('')   // date de mariage tapée (JJ/MM/AAAA)
  // Société écrite de plusieurs façons : l'écriture la plus fréquente est proposée, on peut en taper une autre
  let ecriture = $state(point.donnees.variantes?.[0]?.nom || '')
  let autre = $state('')
  // 2.18 : plusieurs portables : pro ou perso pour chacun (le « travail » actuel est proposé pro)
  let roles = $state(Object.fromEntries((point.donnees.numeros || []).map((n) => [n.valeur, n.type === 'travail' ? 'pro' : 'perso'])))
  const retenue = $derived(ecriture === '__autre' ? autre.trim() : ecriture)
  const aChanger = $derived(point.motif === 'societe'
    ? d.fiches - (d.variantes.find((v) => v.nom === retenue)?.nombre || 0) : 0)
  const d = point.donnees
  // 3.6 : proposition d'un invité (arbre de Sillage) : date ou nom repris tel quel, modifiable avant d'écrire
  const CHAMP_PROP = { naissance: 'Date de naissance', deces: 'Date de décès', mariage: 'Date de mariage', prenom: 'Prénom', nom: 'Nom' }
  const LIEN_PROP = { parent: 'un parent', enfant: 'un enfant', conjoint: 'un conjoint', frere_soeur: 'un frère ou une sœur', autre: 'un autre lien' }
  const morceaux = (d.nom || '').trim().split(/\s+/)
  let propDate = $state(point.motif === 'proposition_invite' && d.type === 'date' ? d.valeur || '' : '')
  let propPrenom = $state(point.motif === 'proposition_invite' && d.type === 'nom'
    ? (d.champ === 'prenom' ? d.valeur : morceaux[0] || '') : '')
  let propNom = $state(point.motif === 'proposition_invite' && d.type === 'nom'
    ? (d.champ === 'nom' ? d.valeur : morceaux.slice(1).join(' ')) : '')

  const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre']
  // « 1985-03-14 » → « 14 mars 1985 » ; « --03-14 » (année inconnue) → « 14 mars »
  const dateLisible = (v) => {
    const m = /^(\d{4}|-)-(\d{2})-(\d{2})$/.exec(v || '')
    if (!m) return v
    const j = Number(m[3])
    return `${j === 1 ? '1er' : j} ${MOIS[Number(m[2]) - 1]}${m[1] !== '-' ? ' ' + m[1] : ''}`
  }
  const SERVICE = { immich: 'Immich', treemich: 'Treemich', telegram: 'Telegram', instagram: 'Instagram',
                    whatsapp: 'WhatsApp', facebook: 'Facebook' }
  const CHAMPS = { societe: 'Société', fonction: 'Fonction', courriel: 'Courriel' }

  function resume(f) {
    if (!f) return []
    return [f.societe, f.fonction, ...(f.telephones || []).map((t) => t.affichage || t.valeur),
            ...(f.courriels || []).map((c) => c.valeur)].filter(Boolean)
  }

  function ecartsConflit(a, b) {
    const noms = { prenom: 'Prénom', nom: 'Nom', societe: 'Société', fonction: 'Fonction', anniversaire: 'Anniversaire',
                   notes: 'Notes', telephones: 'Téléphones', courriels: 'Courriels', adresses: 'Adresses', groupes: 'Groupes' }
    const texte = (v) => Array.isArray(v) ? v.map((x) => x.affichage || x.valeur || x.rue || x).join(', ') : (v || '')
    return Object.keys(noms).filter((k) => texte(a?.[k]) !== texte(b?.[k]))
      .map((k) => ({ libelle: noms[k], mienne: texte(a?.[k]), iphone: texte(b?.[k]) }))
  }

  async function faire(action, valeur, messageOk) {
    attente = true
    try {
      const res = await api.post(`/api/a-traiter/${encodeURIComponent(point.id)}`, { action, valeur })
      ontraite(point)
      if (res?.jeton || res?.etag || res?.uid) await apresEcriture(res, res?.message || messageOk || 'Écrit dans iCloud.')
      else dire(res?.message || messageOk || 'C\'est noté.')
    } catch (e) { erreur(e) } finally { attente = false }
  }
</script>

<article class="point feuille">
  <header>
    <Avatar uid={point.uid} nom={point.nom} photo={false} taille={36} />
    <div class="qui">
      {#if point.uid && point.motif !== 'iphone_supprimee'}
        <a class="nom titre" href={'#/contacts/' + encodeURIComponent(point.uid)}>{point.nom}</a>
      {:else}
        <span class="nom titre">{point.nom}</span>
      {/if}
      <span class="motif">{point.titre}</span>
    </div>
  </header>

  <div class="corps">
    {#if point.motif === 'iphone_modifiee'}
      <Changements champs={d.champs} />
    {:else if point.motif === 'iphone_nouvelle' || point.motif === 'import' || point.motif === 'iphone_supprimee'}
      <p class="discret">{resume(d.fiche).join(', ') || 'Fiche sans téléphone ni courriel.'}</p>
      {#if point.motif === 'import'}<p class="discret">Depuis {d.fichier}</p>{/if}
    {:else if point.motif === 'conflit'}
      <p>Tu as modifié cette fiche pendant qu'elle changeait sur l'iPhone. Rien n'a été écrasé.</p>
      <dl class="conflit">
        {#each ecartsConflit(d.voulue, d.iphone) as e}
          <dt class="discret">{e.libelle}</dt>
          <dd><span class="etiquette">Toi</span> {e.mienne || '(vide)'}</dd>
          <dd><span class="etiquette">iPhone</span> {e.iphone || '(vide)'}</dd>
        {/each}
      </dl>
    {:else if point.motif === 'linkedin'}
      <dl class="conflit">
        {#each Object.entries(d.changements) as [champ, v]}
          <dt class="discret">{CHAMPS[champ]}</dt>
          <dd>{#if d.actuel?.[champ]}<span class="avant">{d.actuel[champ]}</span>{/if} <span class="apres">{v}</span></dd>
        {/each}
      </dl>
    {:else if point.motif === 'doublon'}
      <p>Avec <a href={'#/contacts/' + encodeURIComponent(d.b)}>{point.autre}</a> : {d.raisons.join(', ')}.</p>
    {:else if point.motif === 'arbre_partage'}
      <!-- 3.19 : après une fusion de deux fiches dans Racines -->
      <p>{d.noms.join(' et ')} sont reliés à la même personne de l'arbre : souvent deux fiches de la même personne
        (à réunir), sinon une liaison à corriger sur l'une des deux.</p>
    {:else if point.motif === 'forme'}
      <ul class="ecarts">
        {#each d.ecarts as e}<li><span class="avant">{e.avant}</span> <span class="apres">{e.apres}</span></li>{/each}
      </ul>
    {:else if point.motif === 'portables'}
      <ul class="portables" aria-label="Portables de la fiche">
        {#each d.numeros as n}
          <li class="portable">
            <span class="numero">{n.affichage} <span class="discret">(aujourd'hui : {n.type})</span></span>
            <span class="roles" role="group" aria-label={'Type de ' + n.affichage}>
              <button type="button" class="role" aria-pressed={roles[n.valeur] === 'pro'} title="Travail"
                      onclick={() => (roles = { ...roles, [n.valeur]: 'pro' })}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 12h18"/></svg>
                <span>Travail</span></button>
              <button type="button" class="role" aria-pressed={roles[n.valeur] === 'perso'} title="Mobile"
                      onclick={() => (roles = { ...roles, [n.valeur]: 'perso' })}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/></svg>
                <span>Mobile</span></button>
            </span>
          </li>
        {/each}
      </ul>
    {:else if point.motif === 'emoji'}
      <p>{d.emoji} dans {d.champs.join(', ')}, mais pas dans le groupe {d.groupe}.</p>
    {:else if point.motif === 'liaison'}
      <p>Personne Immich proche : <strong>{d.immich.nom}</strong> ({d.immich.score} %{d.immich.naissance ? `, née le ${d.immich.naissance.slice(0, 10)}` : ''}).</p>
    {:else if point.motif === 'date'}
      <fieldset class="choix">
        <legend class="discret">Date à garder partout</legend>
        {#each [...new Set(Object.values(d.valeurs).filter(Boolean))] as v}
          <label><input type="radio" name={'date-' + point.id} value={v} bind:group={date} />
            {dateLisible(v)}{#if v.startsWith('--')}<span class="discret"> (sans année : fiche seulement)</span>{/if} <span class="discret">({Object.entries(d.valeurs).filter(([, x]) => x === v).map(([k]) => k === 'carnet' ? 'fiche' : SERVICE[k]).join(', ')})</span></label>
        {/each}
      </fieldset>
    {:else if point.motif === 'nom'}
      <p>Dans {SERVICE[d.service]} : <span class="avant">{d.actuel}</span> <span class="apres">{d.voulu}</span></p>
    {:else if point.motif === 'reseau'}
      <p>Dans {SERVICE[d.service]} : <strong>{d.nom || d.pseudo}</strong>{#if d.pseudo && d.nom}{' '}<span class="discret">@{d.pseudo}</span>{/if}</p>
      <p class="discret">Raison : {d.raison}.{#if d.telephone} Numéro absent de la fiche : {d.telephone}.{/if}</p>
    {:else if point.motif === 'relations'}
      <ul class="ecarts">{#each d.ajouts as a}<li><span class="apres">{a.valeur}</span> <span class="discret">({a.type})</span></li>{/each}</ul>
    {:else if point.motif === 'societe'}
      <p>{d.fiches} fiches portent ce nom de société, écrit de {d.variantes.length} façons.{#if !d.sur}{' '}<span class="discret">Vérifie que c'est bien la même société : les écritures diffèrent par plus que les majuscules et les accents.</span>{/if}</p>
      <fieldset class="choix">
        <legend class="discret">Écriture à garder partout</legend>
        {#each d.variantes as v}
          <label><input type="radio" name={'soc-' + point.id} value={v.nom} bind:group={ecriture} /> {v.nom} <span class="discret">({v.nombre} fiche{v.nombre > 1 ? 's' : ''})</span></label>
        {/each}
        <label><input type="radio" name={'soc-' + point.id} value="__autre" bind:group={ecriture} /> Autre écriture
          {#if ecriture === '__autre'}<input class="autre" bind:value={autre} aria-label="Autre écriture" autocomplete="off" />{/if}</label>
      </fieldset>
    {:else if point.motif === 'genre'}
      {#if d.notes?.length}
        <p>Noté « {[...new Set(d.notes.map((n) => n.type))].join(' », « ')} » sur {d.notes.length > 1 ? 'les fiches' : 'la fiche'} de
          {d.notes.map((n) => n.fiche).join(', ')}.</p>
      {/if}
    {:else if point.motif === 'genre_treemich'}
      <p>carnet dit <span class={'propose genre-' + d.carnet}>{d.carnet}</span>, Treemich dit
        <span class={'propose genre-' + d.treemich}>{d.treemich}</span>. Lequel garder ?</p>
    {:else if point.motif === 'lien_genre'}
      <p>{d.valeur} : <span class="avant">{d.de}</span> <span class="apres">{d.vers}</span>
        <span class="discret">({d.genre === 'autre' ? 'genre : autre' : d.genre})</span></p>
    {:else if point.motif === 'conjoint_treemich'}
      <!-- 3.5 : date de mariage sur la fiche, mais pas de couple dans l'arbre (le mariage s'y range sur le couple) -->
      <p>{d.nom} a une date de mariage ({dateLisible(d.mariage)}), mais n'a pas de conjoint dans Treemich.</p>
      {#if d.possible}
        <p>Conjoint choisi sur la fiche : <strong>{d.conjoint}</strong>, relié(e) à Treemich. carnet peut créer le couple
          dans l'arbre, puis y écrire la date.</p>
      {:else if d.conjoint}
        <p class="discret">Conjoint choisi sur la fiche : {d.conjoint}, mais sa fiche n'est pas reliée à Treemich. Ajoute
          cette personne dans Treemich (carnet n'y crée jamais de personne), relie sa fiche (bloc Liaisons), et le couple
          pourra être créé d'ici.</p>
      {:else}
        <p class="discret">Aucun conjoint n'est choisi sur la fiche : modifie-la et choisis le conjoint sous la date de mariage.</p>
      {/if}
    {:else if point.motif === 'proposition_invite'}
      <p class="discret">Proposé par {d.invites?.length ? d.invites.join(', ') : 'un invité'}{d.sejour?.du ? ` (séjour du ${dateLisible(d.sejour.du)})` : ''}, depuis l'arbre de Sillage.</p>
      {#if d.type === 'date'}
        <p>{CHAMP_PROP[d.champ]}{d.champ === 'mariage' && d.autre_nom ? ` avec ${d.autre_nom}` : ''} :
          <span class="apres">{d.valeur ? dateLisible(d.valeur) : '(à retirer : date fausse)'}</span></p>
        <label class="saisie-date"><span class="discret">Date à écrire dans Treemich (AAAA, AAAA-MM ou AAAA-MM-JJ)</span>
          <input bind:value={propDate} placeholder="1952-04-18" inputmode="numeric" autocomplete="off" /></label>
      {:else if d.type === 'nom'}
        <p>{CHAMP_PROP[d.champ]} : <span class="apres">{d.valeur}</span></p>
        <div class="saisie-nom">
          <label><span class="discret">Prénom</span><input bind:value={propPrenom} autocomplete="off" /></label>
          <label><span class="discret">Nom</span><input bind:value={propNom} autocomplete="off" /></label>
        </div>
      {:else}
        <p>Il manque {d.type === 'personne' ? 'une personne' : LIEN_PROP[d.lien] || 'un lien'}{d.autre_nom ? ` : ${d.autre_nom}` : ''}{d.valeur ? ` (${d.valeur})` : ''}.</p>
        <p class="discret">carnet ne crée jamais de personne ni de lien : fais-le dans Treemich, puis « C'est fait ».</p>
      {/if}
      {#if d.mot}<blockquote class="mot">« {d.mot} »</blockquote>{/if}
    {:else if point.motif === 'mariage'}
      <p>{d.couple} forment un couple dans Treemich, sans date de mariage.</p>
      <label class="saisie-date"><span class="discret">Date du mariage ou du PACS</span>
        <input bind:value={saisie} placeholder="12/06/2010" inputmode="numeric" autocomplete="off" /></label>
      <p class="discret">Elle sera écrite dans Treemich et sur la fiche iCloud de chaque conjoint relié.</p>
    {:else if point.motif === 'mariage_different' || point.motif === 'deces_different'}
      {#if d.couple}<p>{d.couple}</p>{/if}
      <fieldset class="choix">
        <legend class="discret">Date à garder partout</legend>
        {#each [...new Set(d.valeurs.map((v) => v.date))] as v}
          <label><input type="radio" name={'date-' + point.id} value={v} bind:group={date} />
            {dateLisible(v)} <span class="discret">({d.valeurs.filter((x) => x.date === v).map((x) => x.source).join(', ')})</span></label>
        {/each}
      </fieldset>
    {/if}
  </div>

  <footer>
    {#if point.motif === 'iphone_modifiee'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('garder', null, 'Modification gardée.')}>Garder</button>
      <button class="bouton" disabled={attente} onclick={() => faire('revenir', null, 'Fiche remise comme avant.')}>Revenir à avant</button>
    {:else if point.motif === 'iphone_nouvelle'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('garder', null, 'Fiche gardée.')}>Garder</button>
      <button class="bouton" onclick={() => aller('contacts', point.uid)}>Corriger</button>
    {:else if point.motif === 'iphone_supprimee'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('confirmer', null, 'Suppression confirmée.')}>Confirmer la suppression</button>
      <button class="bouton" disabled={attente} onclick={() => faire('recreer', null, 'Fiche remise dans iCloud.')}>Remettre la fiche</button>
    {:else if point.motif === 'conflit'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('garder', null, 'Version de l\'iPhone gardée.')}>Garder l'iPhone</button>
      <button class="bouton" disabled={attente} onclick={() => faire('reprendre', null, 'Ta version est écrite.')}>Écrire ma version</button>
    {:else if point.motif === 'import'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('creer', null, 'Fiche créée dans iCloud.')}>Créer dans iCloud</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'arbre_partage'}
      <button class="bouton bouton-principal" onclick={() => aller('fusion', d.a, d.b)}>Comparer et réunir</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer', null, 'Gardés tous les deux.')}>Garder les deux</button>
    {:else if point.motif === 'doublon'}
      <button class="bouton bouton-principal" onclick={() => aller('fusion', d.a, d.b)}>Comparer et réunir</button>
      <button class="bouton" disabled={attente} onclick={() => faire('distincts', null, 'Gardées séparées.')}>Pas la même personne</button>
    {:else if point.motif === 'liaison'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('lier', null, 'Lié à Immich.')}>Lier</button>
      <button class="bouton" disabled={attente} onclick={() => faire('pas_lui', null, 'Plus proposé.')}>Pas lui</button>
    {:else if point.motif === 'date'}
      <button class="bouton bouton-principal" disabled={attente || !date} onclick={() => faire('choisir', date, 'Date écrite partout.')}>Écrire partout</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'nom'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('renommer', null, `Nom écrit dans ${SERVICE[d.service]}.`)}>Renommer dans {SERVICE[d.service]}</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'reseau'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('lier', null, `Lié à ${SERVICE[d.service]}.`)}>Lier</button>
      {#if d.telephone}
        <button class="bouton" disabled={attente} onclick={() => faire('lier_numero', null, 'Lié, numéro ajouté à la fiche.')}>Lier et ajouter le numéro</button>
      {/if}
      <button class="bouton" disabled={attente} onclick={() => faire('pas_lui', null, 'Plus proposé.')}>Pas lui</button>
    {:else if point.motif === 'relations'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('ajouter', null, 'Liens familiaux ajoutés.')}>Ajouter à la fiche</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'societe'}
      <button class="bouton bouton-principal" disabled={attente || !retenue || !aChanger} onclick={() => faire('choisir', retenue)}>
        {attente ? 'Écriture…' : `Écrire sur ${aChanger} fiche${aChanger > 1 ? 's' : ''}`}</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer', null, 'Noté : ces écritures ne seront plus rapprochées.')}>Pas la même société</button>
    {:else if point.motif === 'portables'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('choisir', roles, 'Types des portables écrits dans iCloud.')}>Écrire dans iCloud</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Laisser comme ça</button>
    {:else if point.motif === 'genre'}
      <button class="bouton genre-femme" disabled={attente} onclick={() => faire('choisir', 'femme', 'Genre enregistré.')}>Femme</button>
      <button class="bouton genre-homme" disabled={attente} onclick={() => faire('choisir', 'homme', 'Genre enregistré.')}>Homme</button>
      <button class="bouton genre-autre" disabled={attente} onclick={() => faire('choisir', 'autre', 'Genre enregistré.')}>Autre</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'genre_treemich'}
      <button class={'bouton genre-' + d.carnet} disabled={attente} onclick={() => faire('garder_carnet', null, 'Genre de carnet écrit dans Treemich.')}>Garder {d.carnet} (carnet, écrit dans Treemich)</button>
      <button class={'bouton genre-' + d.treemich} disabled={attente} onclick={() => faire('prendre_treemich', null, 'La fiche reprend le genre de Treemich.')}>Prendre {d.treemich} (Treemich)</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Laisser comme ça</button>
    {:else if point.motif === 'lien_genre'}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('appliquer', null, 'Lien corrigé dans iCloud.')}>Corriger</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Laisser comme ça</button>
    {:else if point.motif === 'conjoint_treemich'}
      {#if d.possible}
        <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('creer', null, 'Couple créé dans Treemich.')}>Créer le couple dans Treemich</button>
      {:else}
        <button class="bouton" onclick={() => aller('contacts', point.uid)}>Ouvrir la fiche</button>
      {/if}
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else if point.motif === 'proposition_invite'}
      {#if d.type === 'date'}
        <button class="bouton bouton-principal" disabled={attente || !propDate.trim()} onclick={() => faire('accepter', propDate.trim(), 'Date écrite dans Treemich.')}>Écrire dans Treemich</button>
      {:else if d.type === 'nom'}
        <button class="bouton bouton-principal" disabled={attente || !(propPrenom.trim() || propNom.trim())} onclick={() => faire('accepter', { prenom: propPrenom.trim(), nom: propNom.trim() }, 'Nom écrit dans Treemich.')}>Écrire dans Treemich</button>
      {:else}
        <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('fait', null, 'Noté.')}>C'est fait</button>
      {/if}
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer', null, 'Proposition rejetée.')}>Rejeter</button>
    {:else if point.motif === 'mariage'}
      <button class="bouton bouton-principal" disabled={attente || !saisie.trim()} onclick={() => faire('ecrire', saisie, 'Date de mariage écrite partout.')}>Écrire la date</button>
      <button class="bouton" disabled={attente} onclick={() => faire('sans', null, 'Noté : la question ne sera plus posée pour ce couple.')}>Pas de mariage ni PACS</button>
    {:else if point.motif === 'mariage_different' || point.motif === 'deces_different'}
      <button class="bouton bouton-principal" disabled={attente || !date} onclick={() => faire('ecrire', date, 'Date écrite partout.')}>Écrire partout</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {:else}
      <button class="bouton bouton-principal" disabled={attente} onclick={() => faire('appliquer', null, 'Écrit dans iCloud.')}>
        {point.motif === 'emoji' ? `Ajouter à ${d.groupe}` : 'Appliquer'}</button>
      <button class="bouton" disabled={attente} onclick={() => faire('ignorer')}>Ignorer</button>
    {/if}
  </footer>
</article>

<style>
  .propose { color: var(--genre); font-weight: 600; }
  .autre { display: inline-block; width: 14rem; max-width: 100%; margin-left: 0.5rem; }
  .saisie-date { display: grid; gap: 0.25rem; max-width: 16rem; }
  .saisie-nom { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .saisie-nom label { display: grid; gap: 0.25rem; flex: 1 1 10rem; }
  .mot { margin: 0.5rem 0 0; padding-left: 0.75rem; border-left: 2px solid var(--color-tranche, rgba(255,255,255,.2)); font-style: italic; }
  .point { padding: 1rem 1rem; display: grid; gap: 0.75rem; }
  header { display: flex; gap: 0.75rem; align-items: center; }
  .qui { display: grid; min-width: 0; }
  .nom { font-size: var(--text-intertitre); color: var(--color-papier); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .motif { color: var(--color-onglet); font-size: var(--text-secondaire); font-weight: 500; }
  .corps { min-width: 0; overflow-wrap: anywhere; }
  footer { display: flex; flex-wrap: wrap; gap: 0.5rem; }
  .conflit { display: grid; grid-template-columns: auto 1fr; gap: 0.25rem 0.75rem; margin-top: 0.5rem; }
  .conflit dt { grid-column: 1 / -1; margin-top: 0.25rem; }
  .conflit dd { grid-column: 1 / -1; }
  .etiquette { display: inline-block; min-width: 3.2rem; color: var(--color-mine); font-size: var(--text-secondaire); }
  .ecarts { display: grid; gap: 0.25rem; }
  .portables { display: grid; gap: 0.5rem; margin: 0; padding: 0; list-style: none; }
  .portable { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem 1rem; padding: 0.25rem 0; border-top: 1px solid var(--color-filet, rgba(255,255,255,.1)); }
  .portable:first-child { border-top: 0; }
  .portable .numero { flex: 1 1 12rem; font-variant-numeric: tabular-nums; }
  .roles { display: inline-flex; gap: 0.5rem; }
  .role { display: inline-flex; align-items: center; gap: 0.5rem; min-height: 2.75rem; padding: 0 0.75rem; border-radius: 999px;
          border: 1px solid var(--color-filet, rgba(255,255,255,.15)); background: transparent; color: inherit; font: inherit; cursor: pointer; }
  .role svg { width: 1.15rem; height: 1.15rem; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
  .role[aria-pressed='true'] { background: var(--color-mine, #e2c98a); border-color: var(--color-mine, #e2c98a); color: #1a1714; font-weight: 600; }
  .choix { display: grid; gap: 0.25rem; }
  .choix label { display: flex; align-items: center; gap: 0.5rem; min-height: 2.5rem; }
  a { color: var(--color-papier); text-decoration-color: var(--color-tranche); }
</style>
