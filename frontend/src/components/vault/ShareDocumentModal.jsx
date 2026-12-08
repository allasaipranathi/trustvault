import { useState } from 'react';
import { Share2 } from 'lucide-react';
import { Button, Modal } from '../ui';
import { ShareDocumentForm } from './ShareDocumentForm';

/**
 * Authenticated modal wrapper for sharing an owned document with a registered user.
 */
export function ShareDocumentModal({
  isOpen,
  documentItem,
  onClose,
  onShareSuccess,
}) {
  const [isSubmitting, setIsSubmitting] = useState(false);

  return (
    <Modal
      isOpen={isOpen}
      onClose={isSubmitting ? undefined : onClose}
      title="Share Document"
      subtitle="Grant registered TrustVault collaborators View Only or Download access"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={isSubmitting}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="tv-share-modal-form"
            variant="primary"
            loading={isSubmitting}
            disabled={isSubmitting}
            leftIcon={<Share2 size={15} />}
          >
            {isSubmitting ? 'Sharing...' : 'Share Document'}
          </Button>
        </>
      }
    >
      {documentItem && (
        <ShareDocumentForm
          formId="tv-share-modal-form"
          documentItem={documentItem}
          showSubmitButton={false}
          onSubmittingChange={setIsSubmitting}
          onShareSuccess={async (createdShare) => {
            await onShareSuccess?.(createdShare);
            onClose?.();
          }}
        />
      )}
    </Modal>
  );
}
