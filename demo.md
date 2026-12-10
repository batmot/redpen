# La page de revue : comment on la branche

Cette page est elle-même le prototype. Surligne n'importe quel passage pour le commenter, clique les réponses aux questions, puis **Send**. Claude répondra dans tes fils de commentaires et la page se rechargera toute seule.

## Comment ça marche

```mermaid
flowchart LR
  A[Claude écrit le Markdown] --> B[Serveur local]
  B --> C[Cette page]
  C -->|Send| D[Claude relancé]
  D -->|répond dans les fils| A
```

Tes commentaires et réponses sont enregistrés au fur et à mesure dans un fichier à part, jamais dans le texte. Fermer l'onglet ne perd rien.

| Ce que tu fais | Ce que Claude reçoit |
| --- | --- |
| Surligner + commenter | Le passage exact et ton commentaire |
| Cliquer une réponse | L'option choisie et ta précision |
| Approuver une proposition | Ta décision, qu'il applique au document |

## Quatre questions pour la suite

```question where
Où doit vivre l'outil ?
+ Dans ta config Claude Code (`~/.claude`) : marche dans tous tes projets
- Dans le dépôt du projet : partagé avec l'équipe

C'est un outil à toi, utile dans tous tes projets.
```

```question name
Comment veux-tu l'appeler quand tu le demandes ?
- `/page`
- `/show`
+ `/review-page`
- `/dog`

Le nom dit ce que ça fait, et ne se confond avec aucune skill existante.
```

```question when
Quand Claude doit-il ouvrir une page sans que tu le demandes ?
+ Bilan de spec, `/grilling` et explications longues
- Dès qu'il attend un avis de ta part
- Jamais : seulement quand je le demande

Une page pour une question rapide coûte plus qu'elle n'apporte ; elle vaut le coup quand il y a beaucoup à lire ou à décider.
```

```question roughdraft
Et Roughdraft ?
+ Le remplacer partout
- Garder les deux pendant un temps

Deux outils de revue, c'est deux façons de faire que Claude doit choisir à chaque fois.
```

## Une proposition

```proposal instructions
Remplacer la section **Roughdraft** de tes instructions globales (`~/.claude/CLAUDE.md`) par une section courte qui dit à Claude quand ouvrir la page de revue, comment écrire les questions, graphes et propositions, et comment répondre dans tes fils.
```
