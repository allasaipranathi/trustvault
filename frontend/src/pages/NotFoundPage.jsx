import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ShieldAlert } from 'lucide-react';
import { Button, Card, CardBody } from '../components/ui';
import { usePageTitle } from '../hooks/usePageTitle';

export function NotFoundPage() {
  usePageTitle('Page Not Found');
  const navigate = useNavigate();

  return (
    <Card>
      <CardBody>
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            textAlign: 'center',
            padding: '3rem 1rem',
            gap: '1rem',
          }}
        >
          <div className="tv-dropzone__icon" aria-hidden="true">
            <ShieldAlert size={28} />
          </div>
          <h1>Vault Route Not Found</h1>
          <p style={{ maxWidth: '420px' }}>
            The requested TRUSTVAULT page does not exist or has moved. Return to
            your encrypted dashboard to continue.
          </p>
          <Button
            variant="primary"
            leftIcon={<ArrowLeft size={16} />}
            onClick={() => navigate('/')}
          >
            Back to Dashboard
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}
