// "Sharma" could be anyone: the first name where many share the surname, unless it is only initials.
const SHARED = new Set(['Sharma', 'Singh', 'Khan', 'Kumar', 'Patel', 'Ali', 'Ahmed', 'Yadav', 'Iyer', 'Malik', 'Shah', 'Hussain', 'Smith', 'Williams', 'Jones', 'Mohammad', 'Rahman', 'Islam', 'Hasan', 'Pandya', 'Marsh', 'Azam', 'Afridi', 'Zaman', 'Ashraf', 'Jadhav']);
export const call = (name) => {
  const w = (name || '').split(' '); const last = w[w.length - 1];
  if (w.length > 2 && /^(de|du|van|der)$/i.test(w[w.length - 2])) return w.slice(1).join(' ');
  if (!SHARED.has(last) || w.length < 2) return last;
  return /^[A-Z]{1,3}$/.test(w[0]) || last === 'Smith' || last === 'Marsh' ? name : w[0];
};
