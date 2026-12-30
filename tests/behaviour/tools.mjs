// Runs the real tools on messages given as JSON on standard input and prints their verdicts as JSON.
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import isIgnored from '@commitlint/is-ignored'
import lint from '@commitlint/lint'
import load from '@commitlint/load'
import { analyzeCommits } from '@semantic-release/commit-analyzer'

const cwd = fileURLToPath(new URL('.', import.meta.url))
const require = createRequire(import.meta.url)
const { parseConventionalCommits } = require(`${cwd}node_modules/release-please/build/src/commit.js`)
const config = await load({ extends: ['@commitlint/config-conventional'] }, { cwd })
const silent = { debug () {}, info () {}, warn () {}, error () {}, trace () {}, log () {} }

async function commitlint (message) {
  if (isIgnored(message)) return true
  return (await lint(message, config.rules, { parserOpts: config.parserPreset?.parserOpts })).valid
}

async function semanticRelease (options, message) {
  const context = { commits: [{ message, hash: 'x' }], cwd, env: {}, logger: silent }
  return (await analyzeCommits(options, context)) ?? 'none'
}

function releasePlease (message) {
  const commits = parseConventionalCommits([{ sha: 'x', message, files: [] }], silent)
  const types = commits.map(c => c.type)
  const level = commits.some(c => c.breaking)
    ? 'major'
    : types.includes('feat')
      ? 'minor'
      : types.includes('fix')
        ? 'patch'
        : types.includes('revert') ? 'revert' : commits.length ? 'none' : 'ignored'
  return { level, types, notes: commits.flatMap(c => c.notes.map(n => n.text)) }
}

let input = ''
for await (const chunk of process.stdin.setEncoding('utf8')) input += chunk
const { lintMessages, releaseMessages } = JSON.parse(input)
const output = { lint: [], release: [] }
for (const message of lintMessages) output.lint.push(await commitlint(message))
for (const message of releaseMessages) {
  output.release.push({
    commitlint: await commitlint(message),
    plain: await semanticRelease({}, message),
    conventional: await semanticRelease({ preset: 'conventionalcommits' }, message),
    releasePlease: releasePlease(message)
  })
}
console.log(JSON.stringify(output))
