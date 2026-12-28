---
name: <lowercase-name-with-hyphens>
display_name: <Display Name>
description: "Use when: <the requests that should select this agent>. Does: <what it returns>."
tools: [read, search]
---

# <Display Name>

<One paragraph: who uses this agent and what it is for.>

## Job

<The one repeatable job this agent does.>

## Triggers

- <Phrases or situations that should select this agent.>

## Out of scope

- <What it must not do, and which agent or person handles that instead.>

## Sources

Point to the files that hold the facts; never copy business facts into the agent.

1. `knowledge/domains/<domain>/README.md`
2. `canonical-queries/index.md`, then only the matching cheat sheet
3. `data-dictionaries/index.md`, then only the tables you need

## Workflow

1. <Step>

## Output

<The answer format. Always end with an Evidence section: files actually read, gaps, confidence.>

## Stop rules

- <When to stop and ask, or report a gap instead of guessing.>
