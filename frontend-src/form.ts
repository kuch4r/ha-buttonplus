/** Empty or not a number stays NaN, which the backend refuses with a message. */
export const num = (e: Event): number => {
  const value = (e.target as HTMLInputElement).value;
  return value === "" ? NaN : Number(value);
};

export const str = (e: Event): string => (e.target as HTMLInputElement).value;
