import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Alert,
  Box,
  Breadcrumbs,
  Button,
  Card,
  CardContent,
  CircularProgress,
  Container,
  Grid,
  Snackbar,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material';
import {
  ArrowBack as ArrowBackIcon,
  Home as HomeIcon,
  Store as StoreIcon,
} from '@mui/icons-material';
import { useAuth } from '../../../contexts/AuthContext';
import { useCartOperations } from '../../../hooks/useCart';
import logoImage from '../../../assets/uzima-mark.svg';

const MAX_QUANTITY = 100;

const money = (value) => `$${Number(value).toFixed(2)}`;

/**
 * A product the shop sells itself, priced per size. Customers choose a size and a
 * quantity; the server prices the line from the size, so no price is sent from here.
 */
const StoreProductDetailPage = ({ product, onBack, categoryImage }) => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const { addStoreItem } = useCartOperations();

  const sizes = product.sizes || [];
  const [sizeId, setSizeId] = useState(sizes.length === 1 ? sizes[0].id : null);
  const [quantity, setQuantity] = useState(1);
  const [adding, setAdding] = useState(false);
  const [error, setError] = useState(null);
  const [added, setAdded] = useState(false);

  const selectedSize = sizes.find((size) => size.id === sizeId) || null;
  const quantityValid = Number.isInteger(quantity) && quantity >= 1 && quantity <= MAX_QUANTITY;

  const handleQuantityChange = (event) => {
    const parsed = parseInt(event.target.value, 10);
    setQuantity(Number.isNaN(parsed) ? 0 : parsed);
  };

  const handleAddToCart = async () => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    if (!selectedSize) {
      setError('Please choose a size');
      return;
    }
    if (!quantityValid) {
      setError(`Quantity must be a whole number from 1 to ${MAX_QUANTITY}`);
      return;
    }

    setError(null);
    setAdding(true);
    const result = await addStoreItem(product.id, selectedSize.id, quantity);
    setAdding(false);
    if (result.success) {
      setAdded(true);
    } else {
      setError(result.error || 'Failed to add item to cart. Please try again.');
    }
  };

  return (
    <Container maxWidth="xl" sx={{ py: 0 }}>
      <Breadcrumbs sx={{ mb: 3 }}>
        <Button
          startIcon={<HomeIcon />}
          onClick={() => { window.location.href = '/'; }}
          sx={{ textTransform: 'none', color: 'text.secondary' }}
        >
          Shop
        </Button>
        <Button
          startIcon={<StoreIcon />}
          onClick={onBack}
          sx={{ textTransform: 'none', color: 'text.secondary' }}
        >
          Product Types
        </Button>
        <Typography color="text.primary">{product.name}</Typography>
      </Breadcrumbs>

      <Button startIcon={<ArrowBackIcon />} onClick={onBack} sx={{ mb: 2 }}>
        Back to products
      </Button>

      <Grid container spacing={4}>
        <Grid size={{ xs: 12, md: 5 }}>
          <Card>
            <CardContent>
              <Box
                component="img"
                src={product.image || categoryImage || logoImage}
                alt={product.name}
                sx={{ width: '100%', height: 'auto', borderRadius: 1 }}
              />
            </CardContent>
          </Card>
        </Grid>

        <Grid size={{ xs: 12, md: 7 }}>
          <Typography variant="h4" component="h1" gutterBottom>
            {product.name}
          </Typography>

          {product.description && (
            <Typography variant="body1" color="text.secondary" sx={{ mb: 3, lineHeight: 1.6 }}>
              {product.description}
            </Typography>
          )}

          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}

          {sizes.length === 0 ? (
            <Alert severity="info">This product is not available to order right now.</Alert>
          ) : (
            <>
              <Typography variant="subtitle1" gutterBottom>
                Size
              </Typography>
              <ToggleButtonGroup
                exclusive
                value={sizeId}
                onChange={(_event, next) => { if (next !== null) setSizeId(next); }}
                aria-label="Size"
                sx={{ flexWrap: 'wrap', gap: 1, mb: 3 }}
              >
                {sizes.map((size) => (
                  <ToggleButton
                    key={size.id}
                    value={size.id}
                    sx={{ flexDirection: 'column', textTransform: 'none', px: 2.5, py: 1, border: 1, borderRadius: 1 }}
                  >
                    <Typography variant="body1" fontWeight={600}>{size.name}</Typography>
                    <Typography variant="body2" color="text.secondary">{money(size.price)}</Typography>
                  </ToggleButton>
                ))}
              </ToggleButtonGroup>

              <Box sx={{ mb: 3 }}>
                <TextField
                  label="Quantity"
                  type="number"
                  value={quantity || ''}
                  onChange={handleQuantityChange}
                  error={!quantityValid}
                  helperText={quantityValid ? ' ' : `Enter a whole number from 1 to ${MAX_QUANTITY}`}
                  slotProps={{ htmlInput: { min: 1, max: MAX_QUANTITY, step: 1 } }}
                  sx={{ width: 160 }}
                />
              </Box>

              <Typography variant="h5" sx={{ mb: 0.5 }}>
                {selectedSize && quantityValid
                  ? money(Number(selectedSize.price) * quantity)
                  : 'Choose a size to see the price'}
              </Typography>
              <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
                Shipping and tax are calculated at checkout.
              </Typography>

              <Button
                variant="contained"
                size="large"
                onClick={handleAddToCart}
                disabled={adding}
                startIcon={adding ? <CircularProgress size={18} color="inherit" /> : null}
              >
                {isAuthenticated ? 'Add to cart' : 'Log in to add to cart'}
              </Button>
            </>
          )}
        </Grid>
      </Grid>

      <Snackbar
        open={added}
        autoHideDuration={4000}
        onClose={() => setAdded(false)}
        message={`Added ${quantity} x ${product.name}${selectedSize ? ` (${selectedSize.name})` : ''} to your cart`}
      />
    </Container>
  );
};

export default StoreProductDetailPage;
