"use client";

import { useCallback, useEffect, useRef } from "react";
import type { ClipboardEvent, KeyboardEvent } from "react";

type OtpInputProps = {
  value: string;
  onChange: (value: string) => void;
  ariaLabel?: string;
  autoFocus?: boolean;
  disabled?: boolean;
  length?: number;
};

export function OtpInput({
  value,
  onChange,
  ariaLabel = "Verification code",
  autoFocus = false,
  disabled = false,
  length = 6
}: OtpInputProps) {
  const digits = Array.from({ length }, (_, index) => value[index] ?? "");
  const otpRefs = useRef<Array<HTMLInputElement | null>>([]);

  const focusDigit = useCallback((index: number) => {
    const target = otpRefs.current[index];
    if (!target) return;
    requestAnimationFrame(() => {
      target.focus();
      target.select();
    });
  }, []);

  useEffect(() => {
    if (autoFocus) {
      focusDigit(0);
    }
  }, [autoFocus, focusDigit]);

  const setDigitsFromArray = useCallback(
    (next: string[]) => onChange(next.join("").slice(0, length)),
    [length, onChange]
  );

  const handleDigitChange = useCallback(
    (index: number, rawValue: string) => {
      const clean = rawValue.replace(/\D/g, "");
      const next = [...digits];

      if (!clean) {
        next[index] = "";
        setDigitsFromArray(next);
        return;
      }

      clean.slice(0, length - index).split("").forEach((digit, offset) => {
        next[index + offset] = digit;
      });
      setDigitsFromArray(next);

      const nextIndex = index + clean.length;
      if (nextIndex < length) {
        focusDigit(nextIndex);
      }
    },
    [digits, focusDigit, length, setDigitsFromArray]
  );

  const handleDigitKeyDown = useCallback(
    (index: number, event: KeyboardEvent<HTMLInputElement>) => {
      if (event.key === "Backspace" && !digits[index] && index > 0) {
        event.preventDefault();
        const next = [...digits];
        next[index - 1] = "";
        setDigitsFromArray(next);
        focusDigit(index - 1);
        return;
      }
      if (event.key === "ArrowLeft" && index > 0) {
        event.preventDefault();
        focusDigit(index - 1);
      }
      if (event.key === "ArrowRight" && index < length - 1) {
        event.preventDefault();
        focusDigit(index + 1);
      }
    },
    [digits, focusDigit, length, setDigitsFromArray]
  );

  const handleDigitPaste = useCallback(
    (index: number, event: ClipboardEvent<HTMLInputElement>) => {
      const clean = event.clipboardData.getData("text").replace(/\D/g, "");
      if (!clean) return;
      event.preventDefault();
      const next = [...digits];
      clean.slice(0, length - index).split("").forEach((digit, offset) => {
        next[index + offset] = digit;
      });
      setDigitsFromArray(next);
      focusDigit(Math.min(index + clean.length, length - 1));
    },
    [digits, focusDigit, length, setDigitsFromArray]
  );

  return (
    <div className="otp-fields" role="group" aria-label={ariaLabel}>
      {digits.map((digit, index) => (
        <div className={digit ? "otp-slot otp-slot--filled" : "otp-slot"} key={`otp-${index}`}>
          <input
            aria-label={`Digit ${index + 1} of ${length}`}
            autoComplete={index === 0 ? "one-time-code" : "off"}
            className="otp-digit"
            disabled={disabled}
            inputMode="numeric"
            maxLength={1}
            onChange={(event) => handleDigitChange(index, event.target.value)}
            onFocus={(event) => event.currentTarget.select()}
            onKeyDown={(event) => handleDigitKeyDown(index, event)}
            onPaste={(event) => handleDigitPaste(index, event)}
            ref={(node) => {
              otpRefs.current[index] = node;
            }}
            value={digit}
          />
        </div>
      ))}
    </div>
  );
}
