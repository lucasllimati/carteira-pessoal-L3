// Os tipos de `lib/api/` são escritos à mão. Aqui cada chamada é comparada com o retrato dos
// formatos da API (`schema.json`, gravado por `scripts/api_schema.py`): campo renomeado, nulo
// esquecido ou valor novo num conjunto fixo falha aqui, e não na tela da pessoa.
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import ts from "typescript";
import { describe, expect, it } from "vitest";

import schemaFile from "./schema.json";

type Shape = {
  ref?: string;
  list?: Shape;
  map?: Shape;
  enum?: (string | number)[];
  any?: Shape[];
  type?: string;
  null?: boolean;
  optional?: boolean;
};
type Model = { fields?: Record<string, Shape>; enum?: (string | number)[] };
type Route = { in?: Shape; out?: Shape };
const schema = schemaFile as unknown as {
  routes: Record<string, Route>;
  models: Record<string, Model>;
};

const folder = fileURLToPath(new URL(".", import.meta.url));
const root = join(folder, "../../..");
const files = readdirSync(folder)
  .filter((name) => name.endsWith(".ts") && !name.endsWith(".test.ts"))
  .map((name) => join(folder, name));
const config = ts.parseJsonConfigFileContent(
  ts.readConfigFile(join(root, "tsconfig.json"), ts.sys.readFile).config,
  ts.sys,
  root,
);
const program = ts.createProgram(files, { ...config.options, noEmit: true, incremental: false });
const checker = program.getTypeChecker();
const { Undefined, Null, StringLike, NumberLike, BooleanLike, Any, Unknown } = ts.TypeFlags;

/** O endereço como na API: `/holdings/${id}?x=1` vira `/holdings/{}`; sem saber, nulo. */
function address(node: ts.Expression): string | null {
  if (ts.isStringLiteralLike(node)) return node.text.split("?")[0];
  if (ts.isConditionalExpression(node)) return address(node.whenTrue);
  if (ts.isTemplateExpression(node)) {
    let text = node.head.text;
    for (const span of node.templateSpans) {
      if (text.includes("?")) break;
      const constant = ts.isIdentifier(span.expression) && variable(span.expression);
      const known =
        constant && ts.isStringLiteralLike(constant)
          ? constant.text
          : text === ""
            ? address(span.expression) // `${loanUrl(id)}/installments`
            : null;
      // `/carteira${pedaço}`: sem barra antes, é a consulta (?x=1) montada à parte.
      if (known === null && !text.endsWith("/")) break;
      text += (known ?? "{}") + span.literal.text;
    }
    return text.split("?")[0];
  }
  if (ts.isCallExpression(node) && ts.isIdentifier(node.expression)) {
    const helper = variable(node.expression);
    if (helper && ts.isArrowFunction(helper) && !ts.isBlock(helper.body))
      return address(helper.body);
  }
  return null;
}

function variable(name: ts.Identifier): ts.Expression | undefined {
  const found = checker.getSymbolAtLocation(name)?.valueDeclaration;
  return found && ts.isVariableDeclaration(found) ? found.initializer : undefined;
}

/** O método escrito na chamada; em `ligar ? "PUT" : "DELETE"`, o primeiro. */
function verb(node: ts.Expression): string {
  if (ts.isConditionalExpression(node)) return verb(node.whenTrue);
  return ts.isStringLiteralLike(node) ? node.text : "?";
}

function methodIn(node: ts.Expression | undefined): string {
  if (!node || !ts.isObjectLiteralExpression(node)) return "GET";
  for (const property of node.properties)
    if (ts.isPropertyAssignment(property) && property.name.getText() === "method")
      return verb(property.initializer);
  return "GET";
}

function routeOf(method: string, path: string): Route | undefined {
  const wanted = path.split("/");
  const matches = Object.keys(schema.routes).filter((key) => {
    const [verb, target] = key.split(" ");
    const parts = target.split("/");
    return (
      verb === method &&
      parts.length === wanted.length &&
      parts.every((part, i) => part === wanted[i] || (part.startsWith("{") && wanted[i] === "{}"))
    );
  });
  return matches.length ? schema.routes[matches[0]] : undefined;
}

const parts = (type: ts.Type) => (type.isUnion() ? type.types : [type]);

/** O que o tipo da web diz e a API não cumpre. `out`: resposta; senão, o que a web envia. */
function compare(
  type: ts.Type,
  shape: Shape,
  at: string,
  out: boolean,
  seen: Set<string>,
): string[] {
  const options = parts(type);
  if (options.some((t) => t.flags & (Any | Unknown))) return [];
  const problems: string[] = [];
  const nullable = options.some((t) => t.flags & Null);
  if (out && shape.null && !nullable && !options.some((t) => t.flags & Undefined))
    problems.push(`${at}: a API pode mandar nulo`);
  if (!out && nullable && !shape.null) problems.push(`${at}: a API não aceita nulo`);
  const solid = options.filter((t) => !(t.flags & (Null | Undefined)));
  const model = shape.ref ? schema.models[shape.ref] : undefined;
  const fixed = shape.enum ?? model?.enum;
  if (fixed) {
    const mine = solid.map((t) => (t.isLiteral() ? t.value : null));
    if (mine.includes(null)) return problems; // string solta: aceita qualquer valor
    const [from, to] = out ? [fixed, mine] : [mine, fixed];
    const extra = from.filter((value) => !(to as unknown[]).includes(value));
    if (extra.length) problems.push(`${at}: valor sem par: ${extra.join(", ")}`);
    return problems;
  }
  if (shape.list) {
    for (const t of solid) {
      const item = checker.isArrayType(t) && checker.getTypeArguments(t as ts.TypeReference)[0];
      if (item) problems.push(...compare(item, shape.list, `${at}[]`, out, seen));
      else problems.push(`${at}: a API usa lista`);
    }
    return problems;
  }
  if (shape.map) {
    for (const t of solid) {
      const item = t.getStringIndexType();
      if (item) problems.push(...compare(item, shape.map, `${at}{}`, out, seen));
    }
    return problems;
  }
  if (model?.fields) {
    for (const t of solid) {
      const mark = `${checker.typeToString(t)}|${shape.ref}|${out}`;
      if (seen.has(mark)) continue;
      seen.add(mark);
      problems.push(...fields(t, model.fields, at, out, seen));
    }
    return problems;
  }
  const flags = {
    string: StringLike,
    number: NumberLike,
    integer: NumberLike,
    boolean: BooleanLike,
  };
  const expected = flags[shape.type as keyof typeof flags];
  if (expected && solid.some((t) => !(t.flags & expected)))
    problems.push(`${at}: a API usa ${shape.type}`);
  return problems;
}

function fields(
  type: ts.Type,
  known: Record<string, Shape>,
  at: string,
  out: boolean,
  seen: Set<string>,
): string[] {
  const problems: string[] = [];
  const mine = new Map(checker.getPropertiesOfType(type).map((p) => [p.name, p]));
  for (const [name, property] of mine) {
    const field = known[name];
    if (!field) {
      problems.push(`${at}.${name}: não existe na API`);
      continue;
    }
    problems.push(...compare(checker.getTypeOfSymbol(property), field, `${at}.${name}`, out, seen));
  }
  if (!out)
    for (const [name, field] of Object.entries(known))
      if (!field.optional && !mine.has(name)) problems.push(`${at}.${name}: a API exige`);
  return problems;
}

/** Diferenças conhecidas, cada uma com o motivo. */
const EXPECTED: Record<string, string> = {
  "getMagicNumber.assets[].custom_class: não existe na API": "a tela preenche com a da posição",
  "createEntry(…).base: a API não aceita nulo": "só a edição manda nulo; o novo sempre tem",
  "confirmIssue(…).kind: valor sem par: cost_pending, zero_cost, ticker_change, sale_shortfall":
    "só o aviso com `fingerprint` mostra o botão de confirmar, e esses não têm",
  "confirmIssue(…).ref_id: a API não aceita nulo": "idem",
  "confirmIssue(…).fingerprint: a API não aceita nulo": "idem",
};

type Found = { name: string; route: string; problems: string[] };

function calls(): { found: Found[]; unknown: string[] } {
  const found: Found[] = [];
  const unknown: string[] = [];
  for (const file of files) {
    if (file.endsWith("client.ts")) continue;
    const source = program.getSourceFile(file)!;
    for (const statement of source.statements) {
      const name = ts.isVariableStatement(statement)
        ? statement.declarationList.declarations[0].name.getText()
        : ts.isFunctionDeclaration(statement)
          ? statement.name!.text
          : null;
      if (!name) continue;
      const visit = (node: ts.Node): void => {
        ts.forEachChild(node, visit);
        if (!ts.isCallExpression(node) || !ts.isIdentifier(node.expression)) return;
        const kind = node.expression.text;
        if (!["request", "jsonRequest", "postJson"].includes(kind)) return;
        const [target, second, third] = node.arguments;
        const method =
          kind === "postJson" ? "POST" : kind === "request" ? methodIn(second) : verb(second);
        const path = address(target);
        const route = path === null ? undefined : routeOf(method, path);
        if (!route) {
          unknown.push(`${name}: ${method} ${path ?? target.getText()}`);
          return;
        }
        const problems: string[] = [];
        const answer = node.typeArguments?.[0];
        if (answer && route.out)
          problems.push(
            ...compare(checker.getTypeFromTypeNode(answer), route.out, name, true, new Set()),
          );
        const body = kind === "postJson" ? second : kind === "jsonRequest" ? third : undefined;
        if (body && route.in)
          problems.push(
            ...compare(checker.getTypeAtLocation(body), route.in, `${name}(…)`, false, new Set()),
          );
        found.push({ name, route: `${method} ${path}`, problems });
      };
      visit(statement);
    }
  }
  return { found, unknown };
}

describe("tipos da web contra a API", () => {
  const { found, unknown } = calls();

  it("acha a rota de cada chamada", () => {
    expect(found.length).toBeGreaterThan(200);
    expect(unknown).toEqual([]);
  });

  it("os campos, os nulos e os valores fixos são os da API", () => {
    const problems = found.flatMap((call) => call.problems);
    expect(problems.filter((problem) => !(problem in EXPECTED))).toEqual([]);
    // Resolvida, a diferença sai da lista.
    expect(Object.keys(EXPECTED).filter((known) => !problems.includes(known))).toEqual([]);
  });
});
