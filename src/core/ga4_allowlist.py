"""
GA4 Allowlist - Valid metrics and dimensions for server-side validation.
This ensures we only query GA4 with supported fields.

Reference: https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema
"""

# GA4 Valid Metrics
VALID_METRICS = {
    # User metrics
    "activeUsers",
    "newUsers",
    "totalUsers",
    "active1DayUsers",
    "active7DayUsers",
    "active28DayUsers",
    
    # Session metrics
    "sessions",
    "sessionsPerUser",
    "engagedSessions",
    "engagementRate",
    "bounceRate",
    "averageSessionDuration",
    "sessionDuration",
    
    # Page/Screen metrics
    "screenPageViews",
    "screenPageViewsPerSession",
    "screenPageViewsPerUser",
    "eventCount",
    "eventCountPerUser",
    "eventsPerSession",
    "userEngagementDuration",
    
    # Conversion metrics
    "conversions",
    "eventValue",
    "totalRevenue",
    "purchaseRevenue",
    "transactions",
    
    # Ecommerce metrics
    "ecommercePurchases",
    "addToCarts",
    "checkouts",
    "itemsViewed",
    "itemsAddedToCart",
    "itemsPurchased",
    "itemRevenue",
    
    # Advertising metrics
    "adClicks",
    "adCost",
    "adImpressions",
    "advertiserAdCost",
    "returnOnAdSpend",
    
    # Other metrics
    "crashAffectedUsers",
    "crashFreeUsersRate",
    "dauPerMau",
    "dauPerWau",
    "wauPerMau",
}

# GA4 Valid Dimensions
VALID_DIMENSIONS = {
    # Time dimensions
    "date",
    "dateHour",
    "dateHourMinute",
    "day",
    "dayOfWeek",
    "dayOfWeekName",
    "hour",
    "month",
    "week",
    "year",
    "yearMonth",
    "yearWeek",
    
    # User dimensions
    "userAgeBracket",
    "userGender",
    "newVsReturning",
    "firstSessionDate",
    "firstUserCampaignName",
    "firstUserMedium",
    "firstUserSource",
    "firstUserSourceMedium",
    
    # Session dimensions
    "sessionCampaignName",
    "sessionDefaultChannelGroup",
    "sessionMedium",
    "sessionSource",
    "sessionSourceMedium",
    
    # Traffic source dimensions
    "source",
    "medium",
    "sourceMedium",
    "campaign",
    "campaignName",
    "defaultChannelGroup",
    
    # Page/Screen dimensions
    "pagePath",
    "pagePathPlusQueryString",
    "pageTitle",
    "landingPage",
    "landingPagePlusQueryString",
    "exitPage",
    "hostname",
    "fullPageUrl",
    "contentGroup",
    "unifiedPagePathScreen",
    "unifiedPageScreen",
    "unifiedScreenClass",
    "unifiedScreenName",
    
    # Geography dimensions
    "country",
    "countryId",
    "region",
    "city",
    "cityId",
    "continent",
    "continentId",
    "subContinent",
    
    # Device dimensions
    "deviceCategory",
    "operatingSystem",
    "operatingSystemVersion",
    "operatingSystemWithVersion",
    "browser",
    "browserVersion",
    "platform",
    "platformDeviceCategory",
    "mobileDeviceBranding",
    "mobileDeviceModel",
    "mobileDeviceMarketingName",
    "screenResolution",
    
    # Event dimensions
    "eventName",
    "isConversionEvent",
    
    # Ecommerce dimensions
    "itemBrand",
    "itemCategory",
    "itemCategory2",
    "itemCategory3",
    "itemCategory4",
    "itemCategory5",
    "itemId",
    "itemName",
    "itemListName",
    "itemListId",
    "itemPromotionName",
    
    # Custom dimensions
    "customEvent",
    "customUser",
}

# Metric aliases - map common terms to GA4 metric names
METRIC_ALIASES = {
    "page views": "screenPageViews",
    "page view": "screenPageViews",
    "pageviews": "screenPageViews",
    "views": "screenPageViews",
    "users": "activeUsers",
    "active users": "activeUsers",
    "new users": "newUsers",
    "sessions": "sessions",
    "bounce rate": "bounceRate",
    "engagement rate": "engagementRate",
    "session duration": "averageSessionDuration",
    "avg session duration": "averageSessionDuration",
    "average session duration": "averageSessionDuration",
    "conversions": "conversions",
    "conversion": "conversions",
    "revenue": "totalRevenue",
    "transactions": "transactions",
    "transaction": "transactions",
    "events": "eventCount",
    "event count": "eventCount",
}

# Dimension aliases - map common terms to GA4 dimension names
DIMENSION_ALIASES = {
    "date": "date",
    "day": "date",
    "daily": "date",
    "hour": "dateHour",
    "hourly": "dateHour",
    "page": "pagePath",
    "page path": "pagePath",
    "url": "pagePath",
    "path": "pagePath",
    "landing page": "landingPage",
    "source": "sessionSource",
    "traffic source": "sessionSource",
    "medium": "sessionMedium",
    "channel": "sessionDefaultChannelGroup",
    "device": "deviceCategory",
    "device type": "deviceCategory",
    "country": "country",
    "city": "city",
    "browser": "browser",
    "os": "operatingSystem",
    "operating system": "operatingSystem",
    "event": "eventName",
    "event name": "eventName",
    "campaign": "sessionCampaignName",
}


def validate_metric(metric: str) -> bool:
    """Check if a metric is valid for GA4 API."""
    return metric in VALID_METRICS


def validate_dimension(dimension: str) -> bool:
    """Check if a dimension is valid for GA4 API."""
    return dimension in VALID_DIMENSIONS


def resolve_metric_alias(alias: str) -> str:
    """Resolve a metric alias to GA4 metric name."""
    normalized = alias.lower().strip()
    return METRIC_ALIASES.get(normalized, alias)


def resolve_dimension_alias(alias: str) -> str:
    """Resolve a dimension alias to GA4 dimension name."""
    normalized = alias.lower().strip()
    return DIMENSION_ALIASES.get(normalized, alias)
