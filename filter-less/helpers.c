#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "helpers.h"

// Convert image to grayscale
void grayscale(int height, int width, RGBTRIPLE image[height][width])
{
    for (int i = 0; i < height; i++)
    {
        for (int j = 0; j < width; j++)
        {
            RGBTRIPLE *p = &image[i][j];
            int average = round((p->rgbtRed + p->rgbtGreen + p->rgbtBlue) / 3.0);
            p->rgbtRed = average;
            p->rgbtGreen = average;
            p->rgbtBlue = average;
        }
    }
}

// Convert image to sepia
void sepia(int height, int width, RGBTRIPLE image[height][width])
{
    for (int i = 0; i < height; i++)
    {
        for (int j = 0; j < width; j++)
        {
            RGBTRIPLE *p = &image[i][j];
            int red = p->rgbtRed;
            int green = p->rgbtGreen;
            int blue = p->rgbtBlue;
            int sepiaRed = round(0.393 * red + 0.769 * green + 0.189 * blue);
            int sepiaGreen = round(0.349 * red + 0.686 * green + 0.168 * blue);
            int sepiaBlue = round(0.272 * red + 0.534 * green + 0.131 * blue);
            p->rgbtRed = sepiaRed > 255 ? 255 : sepiaRed;
            p->rgbtGreen = sepiaGreen > 255 ? 255 : sepiaGreen;
            p->rgbtBlue = sepiaBlue > 255 ? 255 : sepiaBlue;
        }
    }
}

// Reflect image horizontally
void reflect(int height, int width, RGBTRIPLE image[height][width])
{
    for (int i = 0; i < height; i++)
    {
        for (int j = 0; j < width / 2; j++)
        {
            RGBTRIPLE temp = image[i][j];
            image[i][j] = image[i][width - 1 - j];
            image[i][width - 1 - j] = temp;
        }
    }
}

// Blur image
void blur(int height, int width, RGBTRIPLE image[height][width])
{
    RGBTRIPLE(*copy)[width] = malloc(sizeof(RGBTRIPLE) * height * width);
    if (copy == NULL)
    {
        return;
    }
    memcpy(copy, image, sizeof(RGBTRIPLE) * height * width);

    for (int i = 0; i < height; i++)
    {
        for (int j = 0; j < width; j++)
        {
            int red = 0;
            int green = 0;
            int blue = 0;
            int count = 0;
            for (int di = -1; di <= 1; di++)
            {
                for (int dj = -1; dj <= 1; dj++)
                {
                    int r = i + di;
                    int c = j + dj;
                    if (r >= 0 && r < height && c >= 0 && c < width)
                    {
                        red += copy[r][c].rgbtRed;
                        green += copy[r][c].rgbtGreen;
                        blue += copy[r][c].rgbtBlue;
                        count++;
                    }
                }
            }
            image[i][j].rgbtRed = round((float) red / count);
            image[i][j].rgbtGreen = round((float) green / count);
            image[i][j].rgbtBlue = round((float) blue / count);
        }
    }
    free(copy);
}
