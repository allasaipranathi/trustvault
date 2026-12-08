/**
 * Centralized badge variant resolvers for TRUSTVAULT dark theme.
 */

export function getSharingStatusVariant(status) {
  switch (status) {
    case 'Shared':
    case 'Active':
      return 'cyan';
    case 'Expiring Soon':
      return 'warning';
    case 'Revoked':
      return 'danger';
    default:
      return 'neutral';
  }
}

export function getShareRuleVariant(status) {
  switch (status) {
    case 'Active':
      return 'success';
    case 'Expiring Soon':
      return 'warning';
    case 'Revoked':
      return 'danger';
    default:
      return 'neutral';
  }
}

export function getPermissionVariant(permission) {
  return permission === 'DOWNLOAD' ? 'lavender' : 'cyan';
}

export function getAuditStatusVariant(status) {
  switch (status) {
    case 'Success':
      return 'success';
    case 'Warning':
      return 'warning';
    case 'Blocked':
    case 'Danger':
      return 'danger';
    default:
      return 'neutral';
  }
}
