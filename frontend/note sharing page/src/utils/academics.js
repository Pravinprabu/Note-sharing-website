export const YEAR_TO_SEMESTERS = {
  '1st Year': ['Sem 1', 'Sem 2'],
  '2nd Year': ['Sem 3', 'Sem 4'],
  '3rd Year': ['Sem 5', 'Sem 6'],
  '4th Year': ['Sem 7', 'Sem 8'],
};

export const SEMESTER_TO_YEAR = {
  'Sem 1': '1st Year',
  'Sem 2': '1st Year',
  'Sem 3': '2nd Year',
  'Sem 4': '2nd Year',
  'Sem 5': '3rd Year',
  'Sem 6': '3rd Year',
  'Sem 7': '4th Year',
  'Sem 8': '4th Year',
};

export const ALL_YEARS = ['1st Year', '2nd Year', '3rd Year', '4th Year'];
export const ALL_SEMESTERS = ['Sem 1', 'Sem 2', 'Sem 3', 'Sem 4', 'Sem 5', 'Sem 6', 'Sem 7', 'Sem 8'];

/**
 * Dynamically generate even-numbered regulation years so dropdowns stay future-proof.
 * Includes active regulations whose 5-year lifecycle has not yet expired plus upcoming cycles.
 */
export function getRegulationOptions(referenceYear = new Date().getFullYear()) {
  const startEven = referenceYear - 6 - ((referenceYear - 6) % 2);
  const endEven = referenceYear + 2 - ((referenceYear + 2) % 2);
  const options = [];
  for (let yr = startEven; yr <= endEven; yr += 2) {
    if (yr + 5 >= referenceYear) {
      options.push(String(yr));
    }
  }
  return options;
}

export function getSemestersForSelection(selectedDept, selectedYear) {
  if (selectedDept === 'Science and Humanities') {
    return ['Sem 1', 'Sem 2'];
  }
  if (selectedYear && selectedYear !== 'All' && YEAR_TO_SEMESTERS[selectedYear]) {
    return YEAR_TO_SEMESTERS[selectedYear];
  }
  if (selectedDept && selectedDept !== 'All') {
    return ['Sem 3', 'Sem 4', 'Sem 5', 'Sem 6', 'Sem 7', 'Sem 8'];
  }
  return ALL_SEMESTERS;
}

export function getRegEndYear(regYear) {
  const n = parseInt(regYear, 10);
  if (Number.isNaN(n)) return null;
  return n + 5;
}
