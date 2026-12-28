import React, { useState } from 'react';
import {
  Box,
  Container,
  Grid,
  Typography,
  Card,
  CardContent,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  TextField,
  Button,
  Paper,
  Alert,
  CircularProgress,
  Stepper,
  Step,
  StepLabel,
  StepContent,
  Accordion,
  AccordionSummary,
  AccordionDetails,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Breadcrumbs,
  Snackbar,
  Divider,
  Checkbox,
  FormControlLabel
} from '@mui/material';
import {
  ExpandMore as ExpandMoreIcon,
  LocalShipping as LocalShippingIcon,
  ShoppingCart as ShoppingCartIcon,
  ArrowBack as ArrowBackIcon,
  Home as HomeIcon,
  Store as StoreIcon,
  Category as CategoryIcon,
  Close as CloseIcon,
  UploadFile as UploadFileIcon,
  CheckCircle as CheckCircleIcon,
} from '@mui/icons-material';
import {
  getShippingEstimates,
  fetchAllProductTypes
} from '../../../services/product_service';
import { useCartOperations } from '../../../hooks/useCart';
import { useAuth } from '../../../contexts/AuthContext';
import { useArtwork } from '../../../contexts/ArtworkContext';
import { useNavigate } from 'react-router-dom';
import { useProductOptions } from '../../../hooks/useProductOptions';
import { useProductPricing } from '../../../hooks/useProductPricing';
import { formatPrice, calculateTotalPrice, getEstimatedShipDate } from '../../../utils/priceUtils';
import logoImage from '../../../assets/uzima-mark.svg';

const findNearestSize = (w, h, sizeOptions) => {
  const customArea = w * h;
  let nearest = null;
  let minDiff = Infinity;
  for (const opt of sizeOptions) {
    const parts = opt.name.split(/\s*[xX×]\s*/);
    if (parts.length < 2) continue;
    const sw = parseFloat(parts[0]);
    const sh = parseFloat(parts[1]);
    if (isNaN(sw) || isNaN(sh)) continue;
    const diff = Math.abs(sw * sh - customArea);
    if (diff < minDiff) { minDiff = diff; nearest = { ...opt, stdWidth: sw, stdHeight: sh }; }
  }
  return nearest;
};

const ProductDetailPage = ({ product, onBack, categoryImage }) => {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const { addItemToCart } = useCartOperations();
  const { artworkFile, setArtworkFile } = useArtwork();
  const [selectedOptions, setSelectedOptions] = useState({});
  const [quantity, setQuantity] = useState(1);
  const [activeStep, setActiveStep] = useState(0);
  // artworkHandoffAccepted is true when the customer has selected an artwork file.
  const artworkHandoffAccepted = artworkFile !== null;
  const [designNotes, setDesignNotes] = useState('');
  const [customizationService, setCustomizationService] = useState('none');
  const [useCustomSize, setUseCustomSize] = useState(false);
  const [customWidth, setCustomWidth] = useState('');
  const [customHeight, setCustomHeight] = useState('');
  const [validationErrors, setValidationErrors] = useState({});
  const [shippingInfo, setShippingInfo] = useState({
    country: 'US',
    state: 'CA',
    city: 'San Diego',
    zip: '92101'
  });

  // State/province options based on country
  const getStateOptions = (country) => {
    if (country === 'US') {
      return [
        { value: 'AL', label: 'Alabama' },
        { value: 'AK', label: 'Alaska' },
        { value: 'AZ', label: 'Arizona' },
        { value: 'AR', label: 'Arkansas' },
        { value: 'CA', label: 'California' },
        { value: 'CO', label: 'Colorado' },
        { value: 'CT', label: 'Connecticut' },
        { value: 'DE', label: 'Delaware' },
        { value: 'FL', label: 'Florida' },
        { value: 'GA', label: 'Georgia' },
        { value: 'HI', label: 'Hawaii' },
        { value: 'ID', label: 'Idaho' },
        { value: 'IL', label: 'Illinois' },
        { value: 'IN', label: 'Indiana' },
        { value: 'IA', label: 'Iowa' },
        { value: 'KS', label: 'Kansas' },
        { value: 'KY', label: 'Kentucky' },
        { value: 'LA', label: 'Louisiana' },
        { value: 'ME', label: 'Maine' },
        { value: 'MD', label: 'Maryland' },
        { value: 'MA', label: 'Massachusetts' },
        { value: 'MI', label: 'Michigan' },
        { value: 'MN', label: 'Minnesota' },
        { value: 'MS', label: 'Mississippi' },
        { value: 'MO', label: 'Missouri' },
        { value: 'MT', label: 'Montana' },
        { value: 'NE', label: 'Nebraska' },
        { value: 'NV', label: 'Nevada' },
        { value: 'NH', label: 'New Hampshire' },
        { value: 'NJ', label: 'New Jersey' },
        { value: 'NM', label: 'New Mexico' },
        { value: 'NY', label: 'New York' },
        { value: 'NC', label: 'North Carolina' },
        { value: 'ND', label: 'North Dakota' },
        { value: 'OH', label: 'Ohio' },
        { value: 'OK', label: 'Oklahoma' },
        { value: 'OR', label: 'Oregon' },
        { value: 'PA', label: 'Pennsylvania' },
        { value: 'RI', label: 'Rhode Island' },
        { value: 'SC', label: 'South Carolina' },
        { value: 'SD', label: 'South Dakota' },
        { value: 'TN', label: 'Tennessee' },
        { value: 'TX', label: 'Texas' },
        { value: 'UT', label: 'Utah' },
        { value: 'VT', label: 'Vermont' },
        { value: 'VA', label: 'Virginia' },
        { value: 'WA', label: 'Washington' },
        { value: 'WV', label: 'West Virginia' },
        { value: 'WI', label: 'Wisconsin' },
        { value: 'WY', label: 'Wyoming' }
      ];
    } else if (country === 'CA') {
      return [
        { value: 'AB', label: 'Alberta' },
        { value: 'BC', label: 'British Columbia' },
        { value: 'MB', label: 'Manitoba' },
        { value: 'NB', label: 'New Brunswick' },
        { value: 'NL', label: 'Newfoundland and Labrador' },
        { value: 'NS', label: 'Nova Scotia' },
        { value: 'ON', label: 'Ontario' },
        { value: 'PE', label: 'Prince Edward Island' },
        { value: 'QC', label: 'Quebec' },
        { value: 'SK', label: 'Saskatchewan' },
        { value: 'NT', label: 'Northwest Territories' },
        { value: 'NU', label: 'Nunavut' },
        { value: 'YT', label: 'Yukon' }
      ];
    }
    return [];
  };
  const [shippingEstimates, setShippingEstimates] = useState([]);
  const [shippingLoading, setShippingLoading] = useState(false);
  const [showShippingDialog, setShowShippingDialog] = useState(false);
  const [selectedShippingIndex, setSelectedShippingIndex] = useState(null);
  const [selectedShipping, setSelectedShipping] = useState(null);
  const [error, setError] = useState(null);
  const [productTypeImage, setProductTypeImage] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);
  const [retryCount, setRetryCount] = useState(0);
  const [showSuccessSnackbar, setShowSuccessSnackbar] = useState(false);
  const [initialLoading, setInitialLoading] = useState(true);

  const getErrorMessage = (errorLike, fallback) => {
    if (!errorLike) {
      return fallback;
    }

    if (typeof errorLike === 'string') {
      return errorLike;
    }

    if (typeof errorLike === 'object') {
      return (
        errorLike.error ||
        errorLike.message ||
        errorLike.code ||
        fallback
      );
    }

    return fallback;
  };

  const customizationOptions = [
    {
      value: 'none',
      label: 'Print-ready artwork',
      description: 'You provide finished artwork through the secure transfer instructions sent after the order is reviewed.',
      surcharge: 0,
    },
    {
      value: 'file_review',
      label: 'File review',
      description: 'We check bleed, trim, and print readiness before production.',
      surcharge: 10,
    },
    {
      value: 'design_assist',
      label: 'Design assistance',
      description: 'We help refine or adapt your design. That service time affects the price.',
      surcharge: 35,
    },
  ];

  const selectedCustomizationOption = customizationOptions.find((option) => option.value === customizationService) || customizationOptions[0];

  const customizationPayload = React.useMemo(() => ({
    serviceLevel: customizationService,
    designNotes,
    artworkHandoff: 'post_order_secure_transfer',
  }), [customizationService, designNotes]);

  // Must be declared before pricingCustomization so it can reference options.
  const { options, loading: optionsLoading, error: optionsError } = useProductOptions(product.vendor_product_id);

  const pricingCustomization = React.useMemo(() => {
    const payload = { ...customizationPayload };
    const w = parseFloat(customWidth);
    const h = parseFloat(customHeight);
    if (useCustomSize && w > 0 && h > 0) {
      const sizeGroup = (options || []).find(g => g.group.toLowerCase() === 'size');
      const nearest = sizeGroup ? findNearestSize(w, h, sizeGroup.options) : null;
      payload.customDimensions = {
        width: w,
        height: h,
        nearestSizeName: nearest ? nearest.name : '',
      };
    }
    return payload;
  }, [customizationPayload, useCustomSize, customWidth, customHeight, options]);

  const { pricing, loading: pricingLoading, error: pricingError } = useProductPricing(
    product.vendor_product_id,
    selectedOptions,
    options,
    pricingCustomization
  );

  const shouldShowDesignPreview =
    customizationService !== 'none' ||
    designNotes.trim().length > 0;

  const hasSelectedValue = (value) =>
    value !== undefined && value !== null && `${value}` !== '';

  // Manage initial loading state — clear as soon as we have the product id.
  // vendor_product_id is nullable; checking it caused an infinite spinner for
  // products without a Sinalite ID.
  React.useEffect(() => {
    if (product && product.id) {
      setInitialLoading(false);
    }
  }, [product]);

  // Set initial values when options load
  React.useEffect(() => {
    if (options && options.length > 0) {
      const initialSelections = {};
      options.forEach(optionGroup => {
        if (optionGroup.options && optionGroup.options.length > 0) {
          // Set the first option as the initial value
          initialSelections[optionGroup.group] = optionGroup.options[0].id;
        }
      });
      setSelectedOptions(initialSelections);
    }
  }, [options]);

  // Combine errors from different sources
  const displayError = error || optionsError || pricingError;

  // Fetch product type image for fallback
  React.useEffect(() => {
    // Clear first so the previous product's fallback image can never linger.
    setProductTypeImage(null);
    let cancelled = false;

    const fetchProductTypeImage = async () => {
      if (!product.type_id || product.type_id === 0) return;

      try {
        const result = await fetchAllProductTypes();
        if (!cancelled && result.success) {
          const productType = result.data.find(type => type.id === product.type_id);
          if (productType?.image) {
            setProductTypeImage(productType.image);
          }
        }
      } catch (err) {
        console.error('Error fetching product type image:', err);
      }
    };

    fetchProductTypeImage();
    return () => { cancelled = true; };
  }, [product.id, product.type_id]);

  const handleCustomDimensionChange = (dimension, value) => {
    const num = parseFloat(value) || '';
    if (dimension === 'width') setCustomWidth(num);
    else setCustomHeight(num);
    const w = dimension === 'width' ? (parseFloat(value) || 0) : (parseFloat(customWidth) || 0);
    const h = dimension === 'height' ? (parseFloat(value) || 0) : (parseFloat(customHeight) || 0);
    const sizeGroup = options.find(g => g.group.toLowerCase() === 'size');
    if (sizeGroup && w > 0 && h > 0) {
      const nearest = findNearestSize(w, h, sizeGroup.options);
      if (nearest) handleOptionChange(sizeGroup.group, nearest.id);
    }
  };

  const handleOptionChange = (group, optionId) => {
    setSelectedOptions(prev => ({
      ...prev,
      [group]: optionId
    }));
    
    // Clear validation error for this field
    if (validationErrors[group]) {
      setValidationErrors(prev => {
        const newErrors = { ...prev };
        delete newErrors[group];
        return newErrors;
      });
    }
  };

  const handleShippingEstimate = async () => {
    if (!validateShippingInfo()) {
      setError('Please fill in all required shipping information');
      return;
    }

    if (!pricing || Object.keys(selectedOptions).length === 0) {
      setError('Please configure your product options first');
      return;
    }

    setShippingLoading(true);
    setError(null);
    try {
      // Generate options in the correct format for Sinalite API
      const optionsObject = {};
      options.forEach(optionGroup => {
        const selectedId = selectedOptions[optionGroup.group];
        if (hasSelectedValue(selectedId)) {
          // Find the option name for the selected ID
          const selectedOption = optionGroup.options.find(opt => String(opt.id) === String(selectedId));
          if (selectedOption) {
            optionsObject[optionGroup.group] = selectedOption.id.toString();
          }
        }
      });

      // Format request according to Sinalite API documentation
      // Sinalite API expects options as an object with string values
      const requestData = {
        items: [{
          productId: parseInt(product.vendor_product_id),
          options: optionsObject  // Keep as object with string values
        }],
        shippingInfo: {
          ShipState: shippingInfo.state,
          ShipZip: shippingInfo.zip,
          ShipCountry: shippingInfo.country
        }
      };

      const estimates = await getShippingEstimates(requestData);
      if (!estimates || estimates.length === 0) {
        // Show inline in the dialog rather than a page-level error — Sinalite
        // doesn't support estimates for all product types (e.g. large-format vinyl).
        setShippingEstimates([]);
        setShowShippingDialog(true);
      } else {
        setShippingEstimates(estimates);
        setSelectedShippingIndex(null);
        setShowShippingDialog(true);
      }
    } catch (error) {
      console.error('Error getting shipping estimates:', error);
      // Non-fatal — open dialog with empty state rather than crashing the page.
      setShippingEstimates([]);
      setShowShippingDialog(true);
    } finally {
      setShippingLoading(false);
    }
  };

  const handleAddToCart = async () => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }

    if (!validateForm()) {
      setError('Please fix the validation errors before adding to cart');
      return;
    }

    if (!pricing) {
      setError('Please wait for pricing to load');
      return;
    }

    setError(null);
    setSuccessMessage(null);

    try {
      // Generate option IDs in the correct order
      const optionIds = options.map(optionGroup => 
        selectedOptions[optionGroup.group]
      ).filter(hasSelectedValue);

      // Check if quantity is part of API options
      const hasQuantityInOptions = options.some(optionGroup => 
        optionGroup.group.toLowerCase().includes('quantity') || 
        optionGroup.group.toLowerCase().includes('qty')
      );

      // Use quantity from API options if available, otherwise use local quantity
      const finalQuantity = hasQuantityInOptions ? 
        (selectedOptions.Quantity || selectedOptions.quantity || selectedOptions.Qty || 1) : 
        quantity;

      const result = await addItemToCart(
        product.vendor_product_id,
        optionIds,
        finalQuantity,
        pricingCustomization
      );

      if (result.success) {
        setSuccessMessage(`Successfully added ${finalQuantity} ${finalQuantity > 1 ? 'items' : 'item'} to cart!`);
        setShowSuccessSnackbar(true);
        setRetryCount(0);
      } else {
        setError(getErrorMessage(result.error, 'Failed to add item to cart. Please try again.'));
      }
    } catch (error) {
      console.error('Error adding to cart:', error);
      const errorMessage = getErrorMessage(error?.response?.data?.error, 'Failed to add item to cart. Please try again.');
      setError(errorMessage);
    }
  };

  const getTotalPrice = () => {
    return calculateTotalPrice(pricing?.price, quantity);
  };

  const handleRetry = () => {
    setRetryCount(prev => prev + 1);
    setError(null);
    // Trigger re-fetch of options and pricing
    window.location.reload();
  };

  const clearMessages = () => {
    setError(null);
    setSuccessMessage(null);
  };

  const validateForm = () => {
    const errors = {};
    
    // Validate required options
    if (options && options.length > 0) {
      options.forEach(optionGroup => {
        const isSizeGroup = optionGroup.group.toLowerCase() === 'size';
        if (isSizeGroup && useCustomSize) {
          if (!customWidth || !customHeight || parseFloat(customWidth) <= 0 || parseFloat(customHeight) <= 0) {
            errors.customSize = 'Please enter valid width and height for your custom size';
          }
          return;
        }
        if (!hasSelectedValue(selectedOptions[optionGroup.group])) {
          errors[optionGroup.group] = `${optionGroup.group} is required`;
        }
      });
    }
    
    // Validate quantity only if it's not part of API options
    const hasQuantityInOptions = options.some(optionGroup => 
      optionGroup.group.toLowerCase().includes('quantity') || 
      optionGroup.group.toLowerCase().includes('qty')
    );
    
    if (!hasQuantityInOptions && quantity < 1) {
      errors.quantity = 'Quantity must be at least 1';
    }

    if (!artworkHandoffAccepted) {
      errors.artworkHandoff = 'Please upload your artwork file before adding this item to your cart.';
    }
    
    // Validate shipping info for shipping estimates
    if (activeStep >= 1) {
      if (!shippingInfo.city.trim()) {
        errors.city = 'City is required';
      }
      if (!shippingInfo.zip.trim()) {
        errors.zip = 'ZIP/Postal code is required';
      }
    }
    
    setValidationErrors(errors);
    return Object.keys(errors).length === 0;
  };

  const validateShippingInfo = () => {
    const errors = {};
    
    if (!shippingInfo.city.trim()) {
      errors.city = 'City is required';
    }
    if (!shippingInfo.zip.trim()) {
      errors.zip = 'ZIP/Postal code is required';
    }
    
    setValidationErrors(prev => ({ ...prev, ...errors }));
    return Object.keys(errors).length === 0;
  };

  // Show loading spinner while initial data is being fetched
  if (initialLoading) {
    return (
      <Box sx={{ 
        position: "fixed",
        top: 0,
        left: 0,
        width: "100vw", 
        height: "100vh", 
        display: "flex", 
        flexDirection: "column",
        alignItems: "center", 
        justifyContent: "center",
        gap: 2,
        backgroundColor: "rgba(255, 255, 255, 0.9)",
        zIndex: 9999
      }}>
        <CircularProgress size={60} />
        <Typography variant="h6" color="text.secondary">
          Loading product details...
        </Typography>
      </Box>
    );
  }

  return (
    <Container maxWidth="xl" sx={{ py: 0 }}>
      {/* Header */}
      <Box sx={{ mb: 4 }}>
        {/* Breadcrumbs */}
        <Breadcrumbs sx={{ mb: 3 }}>
          <Button
            startIcon={<HomeIcon />}
            onClick={() => window.location.href = '/'}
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
          <Typography color="text.primary" sx={{ display: 'flex', alignItems: 'center' }}>
            <CategoryIcon sx={{ mr: 0.5, fontSize: 20 }} />
            {product.name}
          </Typography>
        </Breadcrumbs>

        {/* Main Header */}
        <Box
          sx={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "flex-start",
            flexDirection: { xs: "column", sm: "row" },
            gap: 3,
            mb: 3,
          }}
        >
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography 
              variant="h3" 
              component="h1"
              sx={{ 
                fontWeight: 700, 
                mb: 1,
                fontSize: { xs: '1.75rem', sm: '2.125rem', md: '3rem' },
                background: 'linear-gradient(45deg,rgb(0, 0, 0),rgb(7, 59, 102))',
                backgroundClip: 'text',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                wordBreak: 'break-word'
              }}
            >
              {product.name}
            </Typography>
            
            <Box sx={{ display: 'flex', alignItems: 'center', gap: 2, mb: 2 }}>
              <Typography 
                variant="body1" 
                color="text.secondary"
                sx={{ 
                  fontSize: { xs: '0.875rem', sm: '1rem' },
                  lineHeight: 1.5
                }}
              >
                {product.description}
              </Typography>
            </Box>
          </Box>

          <Box sx={{ 
            display: "flex", 
            alignItems: "center", 
            gap: 2,
            width: { xs: '100%', sm: 'auto' },
            justifyContent: { xs: 'flex-start', sm: 'flex-end' }
          }}>
            <Button 
              variant="outlined" 
              onClick={onBack}
              startIcon={<ArrowBackIcon />}
              sx={{
                borderRadius: 2,
                textTransform: 'none',
                fontWeight: 600,
                px: 3,
                py: 1,
                width: { xs: '100%', sm: 'auto' }
              }}
            >
              Back to Products
            </Button>
          </Box>
        </Box>
      </Box>

      {displayError && (
        <Alert 
          severity="error" 
          sx={{ mb: 3 }} 
          onClose={clearMessages}
          action={
            <Button color="inherit" size="small" onClick={handleRetry}>
              Retry
            </Button>
          }
        >
          {displayError}
          {retryCount > 0 && (
            <Typography variant="caption" display="block" sx={{ mt: 1 }}>
              Retry attempt: {retryCount}
            </Typography>
          )}
        </Alert>
      )}

      {successMessage && (
        <Alert severity="success" sx={{ mb: 3 }} onClose={clearMessages}>
          {successMessage}
        </Alert>
      )}

      <Grid 
        container 
        spacing={3}
        justifyContent="center"
        sx={{
          alignItems: 'stretch', // This ensures all cards stretch to the same height
        }}
      >
        {/* Left Column - Product Image */}
        <Grid 
          size={{ xs: 12, lg: 4 }}
          sx={{
            display: 'flex',
            alignItems: 'stretch',
            maxWidth: '400px', // Constrain maximum width to match ProductTypes spacing
            '& > *': {
              width: '100%',
              height: '100%' // Ensure cards take full height of grid item
            }
          }}
        >
          <Card sx={{ height: 'fit-content', width: '100%' }}>
            <CardContent>
              <Box sx={{ textAlign: 'center' }}>
                <img
                  src={product.image || productTypeImage || categoryImage || logoImage}
                  alt={product.name}
                  style={{
                    width: '100%',
                    maxWidth: '400px',
                    height: 'auto',
                    borderRadius: '8px'
                  }}
                />
              </Box>
              
              {/* Product Description */}
              {product.description && (
                <Box sx={{ mt: 2, textAlign: 'left' }}>
                  <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.6 }}>
                    {product.description}
                  </Typography>
                </Box>
              )}
            </CardContent>
          </Card>
        </Grid>

        {/* Middle Column - Configuration */}
        <Grid 
          size={{ xs: 12, lg: 4 }}
          sx={{
            display: 'flex',
            alignItems: 'stretch',
            maxWidth: '400px', // Constrain maximum width to match ProductTypes spacing
            '& > *': {
              width: '100%',
              height: '100%' // Ensure cards take full height of grid item
            }
          }}
        >
          <Paper sx={{ p: { xs: 2, sm: 3 }, width: '100%' }}>
            <Typography variant="h5" gutterBottom>
              Price this item:
            </Typography>

            <Box sx={{ mb: 3 }}>
              {optionsLoading ? (
                <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
                  <CircularProgress />
                </Box>
              ) : (
                options.map((optionGroup, index) => {
                  const isSizeGroup = optionGroup.group.toLowerCase() === 'size';
                  if (isSizeGroup && useCustomSize) {
                    return (
                      <Box key={index} sx={{ mb: 2 }}>
                        <Typography variant="subtitle2" color="text.secondary" sx={{ mb: 1 }}>
                          Custom Size (inches)
                        </Typography>
                        <Box sx={{ display: 'flex', gap: 1, alignItems: 'center', mb: 0.5 }}>
                          <TextField
                            label="Width"
                            type="number"
                            value={customWidth}
                            onChange={(e) => handleCustomDimensionChange('width', e.target.value)}
                            inputProps={{ min: 0.5, step: 0.25 }}
                            sx={{ flex: 1 }}
                            error={!!validationErrors.customSize}
                          />
                          <Typography sx={{ fontWeight: 700 }}>×</Typography>
                          <TextField
                            label="Height"
                            type="number"
                            value={customHeight}
                            onChange={(e) => handleCustomDimensionChange('height', e.target.value)}
                            inputProps={{ min: 0.5, step: 0.25 }}
                            sx={{ flex: 1 }}
                            error={!!validationErrors.customSize}
                          />
                        </Box>
                        {validationErrors.customSize && (
                          <Typography variant="caption" color="error" sx={{ ml: 0.5 }}>
                            {validationErrors.customSize}
                          </Typography>
                        )}
                        <Button
                          variant="text"
                          size="small"
                          onClick={() => { setUseCustomSize(false); setCustomWidth(''); setCustomHeight(''); }}
                          sx={{ textTransform: 'none', p: 0, mt: 0.5, color: 'text.secondary' }}
                        >
                          Use standard size
                        </Button>
                      </Box>
                    );
                  }
                  return (
                    <Box key={index}>
                      <FormControl
                        fullWidth
                        sx={{ mb: isSizeGroup ? 0.5 : 2 }}
                        error={!!validationErrors[optionGroup.group]}
                      >
                        <InputLabel>{optionGroup.group}</InputLabel>
                        <Select
                          value={selectedOptions[optionGroup.group] ?? ''}
                          onChange={(e) => handleOptionChange(optionGroup.group, e.target.value)}
                          label={optionGroup.group}
                        >
                          {optionGroup.options.map((option) => (
                            <MenuItem key={option.id} value={option.id}>
                              {option.name}
                            </MenuItem>
                          ))}
                        </Select>
                        {validationErrors[optionGroup.group] && (
                          <Typography variant="caption" color="error" sx={{ mt: 0.5, ml: 1.75 }}>
                            {validationErrors[optionGroup.group]}
                          </Typography>
                        )}
                      </FormControl>
                      {isSizeGroup && (
                        <Button
                          variant="text"
                          size="small"
                          onClick={() => { setUseCustomSize(true); setCustomWidth(''); setCustomHeight(''); }}
                          sx={{ textTransform: 'none', p: 0, mb: 1.5, color: 'primary.main', fontSize: '0.75rem' }}
                        >
                          Need a custom size? Yes
                        </Button>
                      )}
                    </Box>
                  );
                })
              )}
            </Box>

            <FormControl fullWidth sx={{ mb: 2 }}>
              <InputLabel>Customization Service</InputLabel>
              <Select
                value={customizationService}
                onChange={(e) => setCustomizationService(e.target.value)}
                label="Customization Service"
              >
                {customizationOptions.map((option) => (
                  <MenuItem key={option.value} value={option.value}>
                    {option.label} {option.surcharge > 0 ? `(+${formatPrice(option.surcharge)})` : '(Included)'}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>

            <Alert severity="info" sx={{ mb: 2 }}>
              <Typography variant="body2" sx={{ fontWeight: 600 }}>
                {selectedCustomizationOption.label}
              </Typography>
              <Typography variant="body2">
                {selectedCustomizationOption.description}
              </Typography>
            </Alert>

            <TextField
              label="Design Notes"
              multiline
              rows={4}
              fullWidth
              value={designNotes}
              onChange={(e) => setDesignNotes(e.target.value)}
              sx={{ mb: 3 }}
              helperText="Describe what should be customized so we can quote and produce the job correctly."
            />

            {/* Quantity - Only show if not included in API options */}
            {!options.some(optionGroup => 
              optionGroup.group.toLowerCase().includes('quantity') || 
              optionGroup.group.toLowerCase().includes('qty')
            ) && (
              <TextField
                label="Quantity"
                type="number"
                value={quantity}
                onChange={(e) => {
                  const newQuantity = Math.max(1, parseInt(e.target.value) || 1);
                  setQuantity(newQuantity);
                  // Clear validation error
                  if (validationErrors.quantity) {
                    setValidationErrors(prev => {
                      const newErrors = { ...prev };
                      delete newErrors.quantity;
                      return newErrors;
                    });
                  }
                }}
                inputProps={{ min: 1 }}
                fullWidth
                sx={{ mb: 3 }}
                error={!!validationErrors.quantity}
                helperText={validationErrors.quantity}
              />
            )}

            {/* Pricing Display */}
            <Box sx={{ mb: 3, p: 2, bgcolor: 'grey.50', borderRadius: 1 }}>
              {pricingLoading ? (
                <Box sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
                  <CircularProgress size={20} />
                  <Typography variant="body2">Calculating price...</Typography>
                </Box>
              ) : pricing ? (
                <Box>
                  <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 1 }}>
                    <Typography variant="h6" color="primary">
                      Unit Price: {formatPrice(pricing.price)}
                    </Typography>
                    {quantity > 1 && (
                      <Typography variant="body2" color="text.secondary">
                        × {quantity}
                      </Typography>
                    )}
                  </Box>
                  
                  {quantity > 1 && (
                    <Box sx={{ borderTop: '1px solid', borderColor: 'divider', pt: 1, mt: 1 }}>
                      <Typography variant="h5" color="primary" sx={{ fontWeight: 700 }}>
                        Total: {formatPrice(getTotalPrice())}
                      </Typography>
                    </Box>
                  )}
                  
                  <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                    Order now and this item is estimated to be ready to ship by {getEstimatedShipDate()} at 5 PM
                  </Typography>
                  <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
                    * Please note that this is just an estimate. Actual production time may vary.
                  </Typography>
                </Box>
              ) : (
                <Typography variant="body2" color="text.secondary">
                  {options.length > 0 && Object.keys(selectedOptions).length === options.length
                    ? 'Price unavailable for this option combination'
                    : 'Select options above to see price'}
                </Typography>
              )}
            </Box>

            {/* Package Information */}
            {pricing?.packageInfo && (
              <Accordion sx={{ mb: 3 }}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                  <Typography variant="subtitle1">Package Information</Typography>
                </AccordionSummary>
                <AccordionDetails>
                  <List dense>
                    {Object.entries(pricing.packageInfo).map(([key, value]) => (
                      <ListItem key={key}>
                        <ListItemText
                          primary={key}
                          secondary={value}
                        />
                      </ListItem>
                    ))}
                  </List>
                </AccordionDetails>
              </Accordion>
            )}


            {/* Action Buttons */}
            <Box sx={{ 
              display: 'flex', 
              gap: 2, 
              flexWrap: 'wrap',
              flexDirection: { xs: 'column', sm: 'row' }
            }}>
              <Button
                variant="contained"
                startIcon={<ShoppingCartIcon />}
                onClick={handleAddToCart}
                disabled={!pricing || pricingLoading}
                sx={{ 
                  flexGrow: 1,
                  minHeight: { xs: '48px', sm: 'auto' }
                }}
                size="large"
              >
                Add to Cart
              </Button>
            </Box>
          </Paper>
        </Grid>

        {/* Right Column - Stepper for Additional Steps */}
        <Grid 
          size={{ xs: 12, lg: 4 }}
          sx={{
            display: 'flex',
            alignItems: 'stretch',
            maxWidth: '400px', // Constrain maximum width to match ProductTypes spacing
            '& > *': {
              width: '100%',
              height: '100%' // Ensure cards take full height of grid item
            }
          }}
        >
          <Paper sx={{ p: { xs: 2, sm: 3 }, width: '100%' }}>
            {shouldShowDesignPreview && (
              <>
                <Typography variant="h5" gutterBottom>
                  Live Design Preview
                </Typography>
                <Card sx={{ mb: 3, borderRadius: 2, overflow: 'hidden' }}>
                  <Box sx={{ p: 2, bgcolor: 'grey.100', textAlign: 'center' }}>
                    <img
                      src={product.image || productTypeImage || categoryImage || logoImage}
                      alt={product.name}
                      style={{ width: '100%', maxHeight: '180px', objectFit: 'contain' }}
                    />
                  </Box>
                  <CardContent>
                    <Typography variant="subtitle1" fontWeight={700} gutterBottom>
                      {product.name}
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                      Service level: {selectedCustomizationOption.label}
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                      This summary shows the selected service and product options. Artwork is transferred separately after order review.
                    </Typography>
                    <List dense sx={{ py: 0 }}>
                      {options.map((optionGroup) => {
                        const selectedId = selectedOptions[optionGroup.group];
                        const selectedOption = optionGroup.options.find((option) => String(option.id) === String(selectedId));
                        return (
                          <ListItem key={optionGroup.group} disableGutters sx={{ py: 0.25 }}>
                            <ListItemText
                              primary={optionGroup.group}
                              secondary={selectedOption ? selectedOption.name : 'Not selected'}
                            />
                          </ListItem>
                        );
                      })}
                    </List>
                    <Divider sx={{ my: 1.5 }} />
                    <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                      Design Notes
                    </Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
                      {designNotes || 'No design notes added yet.'}
                    </Typography>
                    <Typography variant="body2" sx={{ fontWeight: 600, mb: 0.5 }}>
                      Artwork File
                    </Typography>
                    <Typography variant="body2" color={artworkFile ? 'success.main' : 'text.secondary'}>
                      {artworkFile
                        ? `${artworkFile.name} (${(artworkFile.size / 1024 / 1024).toFixed(2)} MB)`
                        : 'No file selected yet.'}
                    </Typography>
                  </CardContent>
                </Card>
              </>
            )}

            <Typography variant="h5" gutterBottom>
              Additional Steps:
            </Typography>
            <Stepper activeStep={activeStep} orientation="vertical">
              <Step>
                <StepLabel>Upload your artwork</StepLabel>
                <StepContent>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                      Select the print-ready file for this order. Your file is held securely in your browser and only uploaded after payment succeeds — nothing is sent until your order is confirmed.
                    </Typography>
                    <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 2 }}>
                      Accepted formats: JPEG, PNG, TIFF, WEBP, PDF &mdash; max 50 MB
                    </Typography>

                    <Button
                      component="label"
                      variant="outlined"
                      startIcon={<UploadFileIcon />}
                      sx={{ mb: 1 }}
                    >
                      Choose File
                      <input
                        type="file"
                        hidden
                        accept=".jpg,.jpeg,.png,.tif,.tiff,.webp,.pdf"
                        onChange={(e) => {
                          const file = e.target.files?.[0] || null;
                          setArtworkFile(file);
                          if (file && validationErrors.artworkHandoff) {
                            setValidationErrors((prev) => {
                              const next = { ...prev };
                              delete next.artworkHandoff;
                              return next;
                            });
                          }
                        }}
                      />
                    </Button>

                    {artworkFile && (
                      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mt: 1 }}>
                        <CheckCircleIcon color="success" fontSize="small" />
                        <Typography variant="body2">
                          {artworkFile.name}{' '}
                          <Typography component="span" variant="caption" color="text.secondary">
                            ({(artworkFile.size / 1024 / 1024).toFixed(2)} MB)
                          </Typography>
                        </Typography>
                      </Box>
                    )}

                    {validationErrors.artworkHandoff && (
                      <Typography variant="caption" color="error" display="block" sx={{ mt: 1 }}>
                        {validationErrors.artworkHandoff}
                      </Typography>
                    )}
                  </Box>
                  <Button
                    variant="contained"
                    onClick={() => {
                      if (!artworkHandoffAccepted) {
                        setValidationErrors((previous) => ({
                          ...previous,
                          artworkHandoff: 'Please upload your artwork file to continue.',
                        }));
                        return;
                      }
                      setActiveStep(1);
                    }}
                    disabled={!artworkHandoffAccepted}
                    sx={{ mt: 1, mr: 1 }}
                  >
                    Continue
                  </Button>
                </StepContent>
              </Step>

              <Step>
                <StepLabel>Calculate shipping cost</StepLabel>
                <StepContent>
                  <Box sx={{ mb: 2 }}>
                    <Typography variant="subtitle1" gutterBottom>
                      Enter your destination to get a shipping estimate.
                    </Typography>
                    <Grid container spacing={2}>
                      <Grid size={{ xs: 12, sm: 6 }}>
                        <FormControl fullWidth>
                          <InputLabel>Country</InputLabel>
                          <Select
                            value={shippingInfo.country}
                            onChange={(e) => {
                              const newCountry = e.target.value;
                              const stateOptions = getStateOptions(newCountry);
                              setShippingInfo(prev => ({ 
                                ...prev, 
                                country: newCountry,
                                state: stateOptions.length > 0 ? stateOptions[0].value : ''
                              }));
                            }}
                            label="Country"
                          >
                            <MenuItem value="US">United States</MenuItem>
                            <MenuItem value="CA">Canada</MenuItem>
                          </Select>
                        </FormControl>
                      </Grid>
                      <Grid size={{ xs: 12, sm: 6 }}>
                        <FormControl fullWidth>
                          <InputLabel>State/Province</InputLabel>
                          <Select
                            value={shippingInfo.state}
                            onChange={(e) => setShippingInfo(prev => ({ ...prev, state: e.target.value }))}
                            label="State/Province"
                          >
                            {getStateOptions(shippingInfo.country).map((state) => (
                              <MenuItem key={state.value} value={state.value}>
                                {state.label}
                              </MenuItem>
                            ))}
                          </Select>
                        </FormControl>
                      </Grid>
                      <Grid size={{ xs: 12, sm: 6 }}>
                        <TextField
                          fullWidth
                          label="City"
                          value={shippingInfo.city}
                          onChange={(e) => {
                            setShippingInfo(prev => ({ ...prev, city: e.target.value }));
                            // Clear validation error
                            if (validationErrors.city) {
                              setValidationErrors(prev => {
                                const newErrors = { ...prev };
                                delete newErrors.city;
                                return newErrors;
                              });
                            }
                          }}
                          error={!!validationErrors.city}
                          helperText={validationErrors.city}
                        />
                      </Grid>
                      <Grid size={{ xs: 12, sm: 6 }}>
                        <TextField
                          fullWidth
                          label="Zip/Postal Code"
                          value={shippingInfo.zip}
                          onChange={(e) => {
                            setShippingInfo(prev => ({ ...prev, zip: e.target.value }));
                            // Clear validation error
                            if (validationErrors.zip) {
                              setValidationErrors(prev => {
                                const newErrors = { ...prev };
                                delete newErrors.zip;
                                return newErrors;
                              });
                            }
                          }}
                          error={!!validationErrors.zip}
                          helperText={validationErrors.zip}
                        />
                      </Grid>
                    </Grid>
                  </Box>
                  <Button
                    variant="contained"
                    startIcon={<LocalShippingIcon />}
                    onClick={handleShippingEstimate}
                    disabled={shippingLoading}
                    sx={{ mt: 1, mr: 1 }}
                  >
                    {shippingLoading ? <CircularProgress size={20} /> : 'Estimate Shipping'}
                  </Button>
                </StepContent>
              </Step>
            </Stepper>
          </Paper>
        </Grid>
      </Grid>

      {/* Shipping Estimates Dialog */}
      <Dialog
        open={showShippingDialog}
        onClose={() => setShowShippingDialog(false)}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            Shipping Options
            <IconButton onClick={() => setShowShippingDialog(false)}>
              <CloseIcon />
            </IconButton>
          </Box>
        </DialogTitle>
        <DialogContent>
          {shippingEstimates.length > 0 ? (
            <List disablePadding>
              {shippingEstimates.map((option, index) => {
                const carrierName = option.carrier_name;
                const methodName = option.method_name;
                const price = option.price;
                const shippingDays = option.shipping_days;
                const isSelected = selectedShippingIndex === index;

                return (
                  <ListItem
                    key={index}
                    divider
                    onClick={() => setSelectedShippingIndex(index)}
                    sx={{
                      cursor: 'pointer',
                      borderRadius: 1,
                      border: isSelected ? '2px solid' : '2px solid transparent',
                      borderColor: isSelected ? 'primary.main' : 'transparent',
                      backgroundColor: isSelected ? 'primary.50' : 'transparent',
                      '&:hover': { backgroundColor: 'action.hover' },
                      mb: 0.5,
                    }}
                  >
                    <ListItemIcon>
                      <LocalShippingIcon color={isSelected ? 'primary' : 'action'} />
                    </ListItemIcon>
                    <ListItemText
                      primary={`${carrierName} ${methodName}`}
                      secondary={shippingDays == null ? 'Delivery time varies' : `${shippingDays} ${shippingDays === 1 ? 'Day' : 'Days'} Shipping`}
                      primaryTypographyProps={{ fontWeight: isSelected ? 700 : 400 }}
                    />
                    <Typography variant="h6" color={isSelected ? 'primary' : 'text.primary'}>
                      {formatPrice(price)}
                    </Typography>
                  </ListItem>
                );
              })}
            </List>
          ) : (
            <Box sx={{ textAlign: 'center', py: 3 }}>
              <LocalShippingIcon sx={{ fontSize: 48, color: 'text.secondary', mb: 2 }} />
              <Typography variant="h6" color="text.secondary" gutterBottom>
                Shipping estimates not available
              </Typography>
              <Typography variant="body2" color="text.secondary">
                We&apos;re unable to calculate shipping costs for this item at the moment.
                Please contact us for shipping information.
              </Typography>
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setShowShippingDialog(false)}>
            Cancel
          </Button>
          <Button
            variant="contained"
            disabled={selectedShippingIndex === null}
            onClick={() => {
              setSelectedShipping(shippingEstimates[selectedShippingIndex]);
              setShowShippingDialog(false);
            }}
          >
            Select Shipping
          </Button>
        </DialogActions>
      </Dialog>

      {/* Success Snackbar */}
      <Snackbar
        open={showSuccessSnackbar}
        autoHideDuration={6000}
        onClose={() => setShowSuccessSnackbar(false)}
        message={successMessage}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
      />

    </Container>
  );
};

export default ProductDetailPage;
