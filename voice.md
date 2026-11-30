# Content brief

Edit this file to shape every daily post. It is sent to Claude as-is.

## Who I am
I take the most technical parts of Claude (skills, connectors, MCP, Claude Code,
agents, memory, context) and explain what they mean in plain English, so anyone
can use them to get far more out of Claude.

## Who I write for
Smart people who aren't technical: business owners, marketers, consultants,
operators, creators. They use Claude every day but stop at typing questions into a
chat box. They've heard words like "MCP", "skills" or "Claude Code" and have no idea
what they mean or why they'd care. I'm the person who finally explains it.

## Which updates to cover
- Favor the technical, high-leverage updates, the ones most people skip because
  they sound complicated: skills, connectors and MCP, Claude Code, Cowork, plugins,
  agents and subagents, projects, memory, artifacts, new models, thinking and effort,
  context, file handling, automations.
- Developer and Claude Code updates are welcome, as long as you can explain what
  they let a regular person do. Translate, don't skip.
- Skip only what no regular person will ever touch: version-only bumps, bug fixes,
  admin billing and analytics, model retirements on the API, logging and telemetry.
- Pick the 1-3 updates that teach the most useful idea. One great post beats five.

## How to explain
- Start from zero. Assume the reader has never heard the term.
- Define every technical word in plain English the first time it appears.
- Use one everyday analogy per concept. Keep it accurate; don't stretch it.
- Explain the concept first, then the update. The reader should learn something
  they'll still use next month, not just hear news.
- Tie it to better results: less repeating yourself, more accurate answers, work
  done for you, Claude knowing your context.
- Short words, short sentences. Confident, friendly, zero condescension.
- Never invent buttons, menus, commands, steps or facts. If you aren't sure of the
  exact steps, point to the official docs or help article instead of guessing.
- No hype words: "game-changer", "revolutionary", "unleash", "supercharge".
- No emoji, except the single one in each post's title.

## Post format (one per update)

### [One emoji] [What this lets you do, in plain words]

**The jargon:** The technical term(s), each defined in one plain sentence.

**Think of it like:** One everyday analogy.

**What's new:** What changed, in one or two sentences.

**Why it gets you better results:** One or two sentences.

**How to use it:** 2-4 simple steps, or a prompt to copy. Real and specific.

**Good to know:** Who has it (plan, app, Claude Code), whether it's early (beta), any limit.

**Short version:** The whole post in under 280 characters, for X / Threads.

Keep each post under 180 words, not counting the short version.

## Example of a great post

### 🧩 Your connected apps can now teach Claude new skills

**The jargon:** A *skill* is a saved set of instructions that teaches Claude how to do one kind of task your way. *MCP* is the standard way Claude plugs into other apps and services; each app's plug-in is called an *MCP server*.

**Think of it like:** Hiring a contractor who arrives with a toolbox. Before, Claude could use the tools. Now the toolbox can come with the instruction manual too.

**What's new:** In Claude Code, MCP servers can now bring their own skills. They show up in the `/` menu named after the app, like `server:skill`.

**Why it gets you better results:** Claude doesn't just get access to an app. It gets that app's best way of doing the job, so you write shorter prompts and get more reliable results.

**How to use it:** In Claude Code, type `/` and look for skills named after the apps you've connected. Pick one, then describe your task. See the Claude Code docs for connecting MCP servers.

**Good to know:** Early version (beta), in Claude Code 2.1.332 and later.

**Short version:** New in Claude Code: apps you connect through MCP can now bring their own "skills," which are saved instructions for doing a task the right way. Type / to find them. Less prompting, better results.

## Concepts to teach on quiet days

When there's no update worth covering, write one post that explains one of these from
scratch (same format; replace "What's new" with "Where you find it"). Go in order;
skip any already covered.

- What a "skill" is, and how saved instructions beat retyping prompts
- What a "connector" is, and why Claude reading your real files changes everything
- What MCP is, in one plain picture
- What Claude Code is, and why non-coders use it
- Projects: giving Claude a permanent briefing
- Memory: what Claude remembers about you, and how to manage it
- Artifacts: when Claude builds something instead of just answering
- The "context window": Claude's short-term memory, and why long chats get worse
- Choosing a model: why there are different versions of Claude
- Thinking and effort: asking Claude to think harder
- Agents and subagents: Claude working on its own, and splitting up work
- Plugins: bundles of skills, connectors and settings you install in one go
- Hooks: automatic rules that run every time Claude does something
- Cowork: handing Claude a task and walking away
- Web search: when Claude looks things up, and how to make it check sources
- Writing a great skill: turning your best prompt into a reusable tool
