# skill-lib

My agent skills.

| Folder | Skill | What it does |
|---|---|---|
| development | netlify-config, netlify-deploy, netlify-frameworks | Netlify setup and deploys |
| verification | no-mistakes | Review, test and PR pipeline |
| misc | epub-to-audiobook | epub to narrated audiobook |
| misc | meal-prep-grocery | Vegetarian meal preps and grocery basket |
| misc | treg | Live data and generation tools |

## Restore

    cp -R development/* verification/* misc/* ~/.claude/skills/

epub-to-audiobook needs `epub2m4b.sh setup` and `setup-mac` again (environments are not stored here).

## Not copied

Reinstall these from their source:

- Plugins (`/plugin`): ponytail, cloudflare, frontend-design, typesafe, i-have-adhd
- Anthropic's document, browser and research skills: they sync with the Claude account, and their licence does not allow copying
