# Scheduling automatic runs

Ask about this at the end of the first run (Q10 in `first-run.md`). Use the
scheduler of the platform you're running on. Record what you set up in the
config's `schedule` block (`platform`, `job_ref` = job id or name).

## The prompt every scheduled job should use
> Run the raindrop-organizer-skill skill in unattended mode: sort new, unsorted and
> untagged Raindrop bookmarks using my saved config, then send me the short
> report. Don't ask questions; queue anything that needs my approval.

The job must have `RAINDROP_TOKEN` available in its environment.

## Hermes Agent
Hermes has built-in cron and can attach skills to a job:
```
hermes cron create "every monday at 9am" "<prompt above>" --skill raindrop-organizer-skill --name raindrop-weekly
```
or `/cron add "every monday at 9am" "<prompt above>" --skill raindrop-organizer-skill`
in chat, or just ask Hermes in plain language (it uses its `cronjob_manage`
tool). Delivery goes to the chat the job was created from, or the configured
target. Docs: https://hermes-agent.nousresearch.com/docs/user-guide/features/cron

## OpenClaw
Use OpenClaw's scheduled jobs (cron) feature: ask the agent in plain language
("every Monday at 9am run /raindrop-organizer-skill unattended and send me the
report"), or use the cron command from your OpenClaw version's docs. Make sure
the skill is enabled for that agent and the token is configured under
`skills.entries.raindrop-organizer-skill`.

## Claude Code
Options, best first:
1. **Scheduled tasks / routines**, if the user's Claude app or Claude Code
   version offers them (for example a `/schedule` command or "scheduled tasks"
   in the desktop app): create a weekly task with the prompt above.
2. **System scheduler + headless Claude Code.** On macOS or Linux, add a
   crontab entry (`crontab -e`):
   ```
   0 9 * * 1  cd ~ && claude -p "<prompt above>" >> ~/.config/raindrop-organizer-skill/cron.log 2>&1
   ```
   cron doesn't load the shell profile, so keep the token in Claude settings
   `env` or the skill's private file (`rd env --init-token-file`). Don't put
   it inline in the crontab.
   On Windows, use Task Scheduler with the same `claude -p` command.
   Headless runs need the permissions to run `python3` on the skill's script
   (allow it in settings, or the run will stall on a permission prompt).

## Any other agent, or none
The script itself has no AI, so a fully mechanical run isn't possible:
classification needs the agent. Use whatever scheduler can start the agent
headless with the prompt above.

## Changing or stopping it
The user can ask to change the time or frequency, or to stop it. Update the
platform job, then the config's `schedule` block. If you can't modify the job
from where you are, give the user the exact command for their platform.
