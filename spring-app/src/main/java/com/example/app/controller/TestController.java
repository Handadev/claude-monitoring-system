    @GetMapping("/error")
    public String error() {
        // This endpoint is for testing purposes only and should not be used in production
        // Returning a controlled error response instead of throwing an exception
        return "Error endpoint - for testing purposes only";
    }