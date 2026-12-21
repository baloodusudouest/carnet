<script>
  // Un geste long de carnet (la nuit, une analyse, un export, un import) : BoutonLong suivi par `suivi.svelte.js`.
  // `cle` : la clé de suivi de l'action ; `onclick` lance l'action (elle appelle tache(), appel(), telecharger() ou envoyer()).
  import Play from '@lucide/svelte/icons/play'
  import BoutonLong from '$lib/components/BoutonLong.svelte'
  import { de } from '$lib/suivi.svelte.js'

  let { cle, libelle, onclick, icone = Play, disabled = false, class: classe = '' } = $props()
  const s = $derived(de(cle))
  const etat = $derived({ en_cours: 'encours', succes: 'fait', echec: 'echec' }[s.etat] ?? 'repos')
</script>

<BoutonLong {libelle} {etat} progression={s.progression} etape={etat === 'encours' ? s.detail : ''}
            raison={etat === 'echec' ? s.detail : ''} {icone} {disabled} {onclick} onrelancer={onclick} class={classe} />
