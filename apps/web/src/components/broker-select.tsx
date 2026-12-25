"use client";

import { useState } from "react";

import type { TradeItem } from "@/lib/api";
import { KNOWN_BROKERS, sameBroker, usedBrokers } from "@/lib/brokers";

import { FIELD, LABEL } from "./ui";

const OTHER = "other";
const NONE = "none";

/**
 * Escolha da corretora numa lista (as que a pessoa já usa primeiro), sem digitar: duas
 * grafias da mesma viravam duas no filtro e nos gráficos. "Outra…" abre um campo de texto, e
 * o nome digitado que já está na lista vira o da lista.
 */
export function BrokerSelect({
  label,
  empty,
  value,
  onChange,
  trades = [],
  className = "",
}: {
  label: string;
  /** O texto da opção sem corretora. */
  empty: string;
  value: string;
  onChange: (name: string) => void;
  /** Os lançamentos da carteira: de onde saem as que a pessoa já usa. */
  trades?: readonly TradeItem[];
  className?: string;
}) {
  const [typing, setTyping] = useState(false);
  const used = usedBrokers(trades);
  // A salva que não está em nenhuma lista continua escolhida.
  if (!typing && value !== "" && !used.includes(value) && !KNOWN_BROKERS.includes(value)) {
    used.push(value);
  }
  const others = KNOWN_BROKERS.filter((name) => !used.includes(name));

  function choose(option: string) {
    setTyping(option === OTHER);
    // O nome leva um prefixo: "none" pode ser o nome de alguém.
    onChange(option.startsWith("=") ? option.slice(1) : "");
  }

  return (
    <div className={`flex min-w-0 flex-col gap-3 ${className}`}>
      <label className={LABEL}>
        {label}
        <select
          value={typing ? OTHER : value === "" ? NONE : `=${value}`}
          onChange={(event) => choose(event.target.value)}
          className={FIELD}
        >
          <option value={NONE}>{empty}</option>
          {used.length > 0 && (
            <optgroup label="Que você já usa">
              {used.map((name) => (
                <option key={name} value={`=${name}`}>
                  {name}
                </option>
              ))}
            </optgroup>
          )}
          <optgroup label="Outras conhecidas">
            {others.map((name) => (
              <option key={name} value={`=${name}`}>
                {name}
              </option>
            ))}
          </optgroup>
          <option value={OTHER}>Outra…</option>
        </select>
      </label>
      {typing && (
        <label className={LABEL}>
          Nome da corretora
          <input
            value={value}
            onChange={(event) =>
              onChange(sameBroker(event.target.value, [...used, ...KNOWN_BROKERS]))
            }
            maxLength={80}
            className={FIELD}
          />
        </label>
      )}
    </div>
  );
}
