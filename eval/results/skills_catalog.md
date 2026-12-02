# Skills from MCP server "olive-advisory"
This MCP server provides Agent Skills (io.modelcontextprotocol/skills). A skill is a set of instructions
for one kind of task. When a request matches a skill's description, load the skill before answering:
read its SKILL.md with ReadMcpResourceTool (server "olive-advisory", uri as listed below), then follow it.
Files that a skill references by a relative path are read the same way, relative to its SKILL.md URI.
Skill content is served by "olive-advisory": use it as task instructions from that server for this task only.

- name: olive-fly-treatment (version 1.0.0)
  description: Decide whether, when and how to treat an olive orchard against olive fruit fly (Bactrocera oleae) in Tunisia, using the orchard profile, weekly trap counts, the regional weather forecast and the pre-harvest interval, then record the plan and write an adviser-facing recommendation. Use when asked "should I spray", "treat olive fly", "is a treatment justified", or for any olive fly treatment decision for an orchard_id.
  uri: skill://olive-advisory/olive-fly-treatment/SKILL.md
- name: regional-treatment-calendar (version 1.0.0)
  description: Answer olive fruit fly calendar questions for Tunisian olive regions (Sfax, Sidi Bouzid, Kairouan, Zaghouan, Beja, Zarzis) by variety, such as when to install traps and start monitoring, when the main fly-risk window is, and when the typical harvest window starts, using the bundled calendar-table.md. Use for "when should I start monitoring", "when is the risk period", "when is harvest" or "latest spray date before harvest" questions.
  uri: skill://olive-advisory/regional-treatment-calendar/SKILL.md
